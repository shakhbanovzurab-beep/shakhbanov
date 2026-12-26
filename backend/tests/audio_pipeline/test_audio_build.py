"""Сборка озвучки целиком: метки, повторное использование и выдача."""

from http import HTTPStatus
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.features.audio import audio_io
from app.features.audio.models import PostAudio
from app.features.audio.reading import audio_for, cues_for, mark_stale
from app.features.audio.schemas import CUES_VERSION, KEY_LENGTH
from app.features.audio.service import AudioBuilder
from app.features.posts.models import PostTranslation
from app.features.users.models import User
from app.shared.enums import AudioStatus, Locale
from app.shared.segmentation import segments_of
from tests.audio_pipeline.audio_fakes import BODY, FakeVoice, SilentJudge
from tests.conftest import make_post


async def _voiced(
    session: AsyncSession,
    author: User,
    storage: dict[str, bytes],
    *,
    slug: str = "audio-post",
    body: str = BODY,
) -> tuple[PostTranslation, FakeVoice, PostAudio]:
    """Материал с собранной озвучкой."""
    del storage
    post = await make_post(session, author, slug=slug, title_ru="Материал с озвучкой", body_md=body)
    translation = post.translations[0]
    voice = FakeVoice()
    result = await AudioBuilder(session, provider=voice, judge=SilentJudge()).build(translation)
    await session.commit()
    return translation, voice, result.audio


async def test_build_marks_are_exact(
    session: AsyncSession,
    author: User,
    storage: dict[str, bytes],
) -> None:
    """Метка каждого куска совпадает с его байтовой границей в файле."""
    translation, voice, record = await _voiced(session, author, storage)
    expected = [item.text for item in segments_of(translation.body_html)]

    assert voice.spoken == expected
    assert record.status == AudioStatus.READY
    assert record.segment_count == len(expected)

    track = storage[record.audio_key or ""]
    assert audio_io.is_frame_aligned(track)
    assert record.duration_ms == audio_io.frame_count(track) * audio_io.FRAME_MS

    rows = sorted(record.segments, key=lambda row: row.ordinal)
    assert rows[0].byte_start == 0
    for previous, row in zip(rows, rows[1:], strict=False):
        assert previous.byte_start + previous.byte_length == row.byte_start
        assert previous.end_ms == row.start_ms
        # Метка выводится из числа кадров, а не измеряется: это и есть
        # гарантия, что подсветка не уедет к концу длинной статьи.
        assert row.start_ms == row.byte_start // audio_io.FRAME_BYTES * audio_io.FRAME_MS
    assert rows[-1].byte_start + rows[-1].byte_length == len(track)


async def test_cues_come_from_our_own_api(
    session: AsyncSession,
    author: User,
    storage: dict[str, bytes],
) -> None:
    """Лента меток отдаётся своим доменом, а не хранилищем.

    Её читает `fetch`, то есть кросс-доменный запрос: файл на CDN упёрся бы в
    CORS, и проигрыватель молча остался бы без подсветки.
    """
    translation, _, record = await _voiced(session, author, storage)
    shown = await audio_for(session, translation.id)
    assert shown is not None
    assert shown.cues_url.startswith("/api/v1/audio/")
    assert f"v={record.text_hash[:KEY_LENGTH]}" in shown.cues_url
    # В хранилище уехала только дорожка.
    assert list(storage) == [record.audio_key]

    cues = await cues_for(session, record.id, record.text_hash[:KEY_LENGTH])
    assert cues.version == CUES_VERSION
    assert cues.duration_ms == record.duration_ms
    assert cues.starts == [row.start_ms for row in sorted(record.segments, key=lambda r: r.ordinal)]


async def test_cues_of_another_version_are_not_served(
    session: AsyncSession,
    author: User,
    storage: dict[str, bytes],
) -> None:
    """Метки чужой версии не отдаются: подсветка съехала бы на всю статью."""
    _, _, record = await _voiced(session, author, storage)
    with pytest.raises(NotFoundError):
        await cues_for(session, record.id, "0" * KEY_LENGTH)


async def test_rebuild_without_changes_synthesizes_nothing(
    session: AsyncSession,
    author: User,
    storage: dict[str, bytes],
) -> None:
    translation, _, record = await _voiced(session, author, storage)
    again = FakeVoice()
    result = await AudioBuilder(session, provider=again, judge=SilentJudge()).build(translation)
    assert again.spoken == []
    assert result.audio.text_hash == record.text_hash


async def test_edited_paragraph_costs_one_synthesis(
    session: AsyncSession,
    author: User,
    storage: dict[str, bytes],
) -> None:
    """Правка одной фразы переозвучивает одну фразу, а не всю статью."""
    translation, _, first = await _voiced(session, author, storage)
    untouched = len(first.segments) - 1
    previous_key = first.audio_key

    from app.shared.content import parse_markdown

    edited = BODY.replace(
        "Четвёртый кусок закрывает материал и по длине не уступает прочим.",
        "Четвёртый кусок переписан заново и стал заметно длиннее прежнего варианта.",
    )
    parsed = parse_markdown(edited, Locale.RU)
    translation.body_md = edited
    translation.body_html = parsed.html
    await session.commit()

    voice = FakeVoice()
    result = await AudioBuilder(session, provider=voice, judge=SilentJudge()).build(translation)
    await session.commit()

    assert len(voice.spoken) == 1
    assert "переписан заново" in voice.spoken[0]
    assert result.reused == untouched
    # Новый отпечаток — новый адрес: файл по прежнему адресу остаётся прежним,
    # и кэш CDN можно держать вечным.
    assert result.audio.audio_key != previous_key
    assert audio_io.is_frame_aligned(storage[result.audio.audio_key or ""])


async def test_removed_paragraph_needs_no_synthesis(
    session: AsyncSession,
    author: User,
    storage: dict[str, bytes],
) -> None:
    """Удаление абзаца не требует ни одной новой записи.

    Оставшиеся фразы не изменились: отпечаток куска считается по тексту,
    голосу и паузе, а номер в него не входит. Пересборка собирается из
    прошлого файла целиком — и обязана пройти, а не упереться в проверку
    пустого набора.
    """
    from app.shared.content import parse_markdown

    translation, _, first = await _voiced(session, author, storage)
    # Число кусков снимается до пересборки: запись та же строка, и после
    # сборки её поля уже новые.
    before = first.segment_count
    shortened = BODY.replace(
        "Четвёртый кусок закрывает материал и по длине не уступает прочим.\n",
        "",
    )
    parsed = parse_markdown(shortened, Locale.RU)
    translation.body_md = shortened
    translation.body_html = parsed.html
    await session.commit()

    voice = FakeVoice()
    result = await AudioBuilder(session, provider=voice, judge=SilentJudge()).build(translation)
    await session.commit()

    assert voice.spoken == []
    assert result.synthesized == 0
    assert result.audio.status == AudioStatus.READY
    assert result.audio.segment_count == before - 1
    assert audio_io.is_frame_aligned(storage[result.audio.audio_key or ""])


async def test_edited_text_retires_the_track(
    session: AsyncSession,
    author: User,
    storage: dict[str, bytes],
) -> None:
    """Пока озвучка не пересобрана, кнопка «Слушать» не показывается."""
    translation, _, record = await _voiced(session, author, storage)
    assert await audio_for(session, translation.id) is not None

    retired = await mark_stale(session, translation.id, ["совсем другой текст"])
    await session.commit()
    assert retired
    assert record.status == AudioStatus.STALE
    assert await audio_for(session, translation.id) is None


async def test_unchanged_text_keeps_the_track(
    session: AsyncSession,
    author: User,
    storage: dict[str, bytes],
) -> None:
    """Перезапуск публикации на том же тексте ничего не гасит."""
    translation, _, _ = await _voiced(session, author, storage)
    texts = [item.text for item in segments_of(translation.body_html)]
    assert not await mark_stale(session, translation.id, texts)
    assert await audio_for(session, translation.id) is not None


async def test_cues_endpoint_is_cacheable_forever(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
    storage: dict[str, bytes],
) -> None:
    """Ответ неизменен, и заголовок обязан это говорить.

    Отпечаток стоит в адресе, другая версия живёт по другому адресу — значит
    ответ можно кэшировать навсегда. Без заголовка каждый запуск
    проигрывателя ходил бы за метками до самой базы.
    """
    _, _, record = await _voiced(session, author, storage)
    version = record.text_hash[:KEY_LENGTH]

    response = await client.get(f"/api/v1/audio/{record.id}/cues?v={version}")
    assert response.status_code == HTTPStatus.OK
    assert "immutable" in (response.headers.get("cache-control") or "")
    assert response.json()["starts"][0] == 0

    stale = await client.get(f"/api/v1/audio/{record.id}/cues?v={'0' * KEY_LENGTH}")
    assert stale.status_code == HTTPStatus.NOT_FOUND


async def test_cues_endpoint_demands_a_version(client: AsyncClient) -> None:
    """Без отпечатка запрос не обслуживается: метки без версии бессмысленны."""
    response = await client.get(f"/api/v1/audio/{uuid4()}/cues")
    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
