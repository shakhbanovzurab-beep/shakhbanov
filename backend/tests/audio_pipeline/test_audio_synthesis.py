"""Сборка озвучки: повтор неудавшегося куска и соединение с базой во время синтеза."""

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.audio.service import AudioBuilder, AudioBuildError
from app.features.audio.tts import Clip
from app.features.users.models import User
from app.shared.enums import AudioStatus
from tests.audio_pipeline.audio_fakes import BODY, FakeVoice, FlakyVoice, SilentJudge
from tests.conftest import make_post


async def test_failed_piece_is_voiced_again(
    session: AsyncSession,
    author: User,
    storage: dict[str, bytes],
) -> None:
    """Непрошедший кусок переозвучивается, а не отменяет всю статью."""
    post = await make_post(session, author, slug="flaky", title_ru="Сорвался", body_md=BODY)
    translation = post.translations[0]
    voice = FlakyVoice("Раздел про озвучку")

    result = await AudioBuilder(session, provider=voice, judge=SilentJudge()).build(translation)
    await session.commit()

    assert result.audio.status == AudioStatus.READY
    assert result.verdict.passed
    assert result.verdict.findings == []
    # Сорвавшаяся фраза отправлена дважды, остальные — по разу.
    assert voice.spoken.count("Раздел про озвучку") == 2
    assert len(voice.spoken) == result.audio.segment_count + 1


async def test_hopeless_piece_stops_the_build(
    session: AsyncSession,
    author: User,
    storage: dict[str, bytes],
) -> None:
    """Кусок, который не выходит и с повторов, отменяет сборку.

    Выпустить статью, где предложение звучит тишиной, хуже, чем не выпустить
    её вовсе: читатель узнает об этом, только дослушав до того места.
    """
    post = await make_post(session, author, slug="hopeless", title_ru="Не вышло", body_md=BODY)
    translation = post.translations[0]
    voice = FlakyVoice("Раздел про озвучку", forever=True)

    with pytest.raises(AudioBuildError):
        await AudioBuilder(session, provider=voice, judge=SilentJudge()).build(translation)
    await session.commit()

    record = await AudioBuilder(session).record_for(translation.id)
    assert record is not None
    assert record.status == AudioStatus.FAILED
    assert record.failure is not None
    # Повторов ровно столько, сколько разрешено настройкой, и ни одним больше.
    assert voice.spoken.count("Раздел про озвучку") == settings.audio_audit_retries + 1


async def test_connection_is_free_while_the_voice_works(
    session: AsyncSession,
    author: User,
    storage: dict[str, bytes],
) -> None:
    """До первой фразы сборка обязана зафиксировать запись и отпустить базу.

    Синтез идёт минутами, и всё это время база не нужна. Соединение, открытое
    и молчащее, живёт до первого, кто его закроет, — и однажды так и вышло:
    статья озвучилась, файл уехал в хранилище, а запись «готово» не легла с
    ошибкой «connection is closed». Открытая транзакция вдобавок держала бы
    автоочистку всю озвучку.
    """
    commits = 0

    @event.listens_for(session.sync_session, "after_commit")
    def _count(_: object) -> None:
        nonlocal commits
        commits += 1

    seen: list[int] = []

    class WatchfulVoice(FakeVoice):
        async def speak(self, text: str) -> Clip:
            seen.append(commits)
            return await super().speak(text)

    post = await make_post(session, author, slug="held", title_ru="Соединение", body_md=BODY)
    # Отсчёт ведётся от начала сборки: подготовка материала фиксирует своё, и
    # без этой черты тест проходил бы и без починки.
    before = commits

    await AudioBuilder(session, provider=WatchfulVoice(), judge=SilentJudge()).build(
        post.translations[0],
    )
    await session.commit()

    assert seen, "синтезатор не вызывался — тест ничего не проверил"
    assert seen[0] > before, "к первой фразе сборка ещё держит незафиксированную запись"
