"""Чтение озвучки на страницу статьи.

Отдельный модуль, а не часть сборки: на странице материала нужен один запрос
по индексу, а сборка тянет за собой синтезатор, кодировщик и судью. Держать их
в цепочке импортов API значило бы поднимать всё это в каждом процессе,
отвечающем на запросы читателей.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.errors import NotFoundError
from app.features.audio.models import PostAudio
from app.features.audio.schemas import CUES_VERSION, KEY_LENGTH, AudioCues
from app.features.media.service import public_url
from app.features.posts.schemas import PostAudioRead
from app.shared.enums import AudioStatus

_MS_IN_SECOND = 1000


async def audio_for(session: AsyncSession, translation_id: UUID) -> PostAudioRead | None:
    """Готовая озвучка языковой версии; None — её нет или она устарела.

    Устаревшая дорожка сознательно не отдаётся. Файл при этом цел и лежит на
    месте, и соблазн показать «почти верную» озвучку велик — но правка текста
    сдвигает номера предложений, и подсветка встанет не на ту фразу, а щелчок
    по абзацу перемотает мимо. Молчащая кнопка честнее сломанной.
    """
    found = await session.execute(
        select(PostAudio).where(
            PostAudio.translation_id == translation_id,
            PostAudio.status == AudioStatus.READY,
        ),
    )
    audio = found.scalar_one_or_none()
    if audio is None or audio.audio_key is None:
        return None

    return PostAudioRead(
        url=public_url(audio.audio_key),
        # Свой домен, а не CDN: ленту читает `fetch`, и кросс-доменный запрос
        # к хранилищу упирался бы в CORS. Отпечаток в адресе делает ответ
        # неизменным и привязывает метки ровно к тому файлу, что рядом.
        cues_url=(
            f"{settings.api_prefix}/audio/{audio.id}/cues"
            f"?v={audio.text_hash[:KEY_LENGTH]}"
        ),
        duration_seconds=audio.duration_ms // _MS_IN_SECOND,
        voice=audio.voice,
        segment_count=audio.segment_count,
        size_bytes=audio.size_bytes,
    )


async def mark_stale(session: AsyncSession, translation_id: UUID, texts: list[str]) -> bool:
    """Снимает озвучку с показа, если слова под ней изменились.

    Вызывается публикацией. Сверяются сами фразы, а не отпечаток настроек:
    устаревание — это про текст, и смена голоса в конфиге не должна гасить
    кнопку «Слушать» на всех материалах сразу. Перезапуск публикации на
    неизменённом тексте, наоборот, не меняет ничего.

    Возвращает признак того, что дорожка устарела именно сейчас.
    """
    found = await session.execute(
        select(PostAudio)
        .where(PostAudio.translation_id == translation_id)
        .options(selectinload(PostAudio.segments)),
    )
    audio = found.scalar_one_or_none()
    if audio is None or audio.status != AudioStatus.READY:
        return False
    if [row.text for row in audio.segments] == texts:
        return False
    audio.status = AudioStatus.STALE
    return True


async def cues_for(session: AsyncSession, audio_id: UUID, fingerprint: str) -> AudioCues:
    """Метки дорожки под её отпечатком; не тот отпечаток — не та дорожка.

    Отпечаток сверяется, а не игнорируется. Страница статьи живёт в кэше
    минутами, и читатель, открывший её до пересборки озвучки, держит в руках
    старый файл; новые метки к нему не подходят, и подсветка съехала бы на всю
    статью. Отказ здесь честнее: слушать можно и без подсветки.
    """
    found = await session.execute(
        select(PostAudio)
        .where(PostAudio.id == audio_id, PostAudio.status == AudioStatus.READY)
        .options(selectinload(PostAudio.segments)),
    )
    record = found.scalar_one_or_none()
    if record is None or record.text_hash[:KEY_LENGTH] != fingerprint:
        raise NotFoundError("Меток для этой версии озвучки нет")
    return AudioCues(
        version=CUES_VERSION,
        duration_ms=record.duration_ms,
        starts=[row.start_ms for row in sorted(record.segments, key=lambda item: item.ordinal)],
    )
