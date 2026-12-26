"""Сборка озвучки материала: от размеченного текста до файла на CDN.

Порядок шагов — текст, синтез, аудит, склейка, выгрузка — важен целиком, но
две вещи в нём стоит назвать отдельно, потому что из них следует всё
остальное.

Первое: озвучивается не Markdown и не исходный текст автора, а те самые куски,
которые помечены в разметке статьи номерами. Читатель видит `data-s="12"`,
синтезатор получил текст под этим же номером, и метка времени записана под
ним же. Другого способа гарантировать, что подсветка стоит на произносимой
фразе, нет: любая вторая нарезка текста разойдётся с первой.

Второе: пересборка не начинается с нуля. Отпечаток куска считается по тексту
вместе с голосом, моделью и паузой, а прошлый файл — это склейка кадров с
известными байтовыми границами. Значит правка одного абзаца стоит синтеза
одного абзаца: остальное вырезается из прошлого файла срезом. Без этого
исправленная запятая означала бы повторную озвучку часового руководства — по
времени и по счёту от провайдера.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import ConflictError
from app.core.logging import get_logger
from app.features.audio import audio_io
from app.features.audio.audit import AudioJudge, Verdict
from app.features.audio.models import AudioSegment, PostAudio
from app.features.audio.planning import Planned, plan, track_fingerprint
from app.features.audio.schemas import KEY_LENGTH
from app.features.audio.synthesis import Synthesis
from app.features.audio.tts import SpeechProvider, build_provider
from app.features.media.service import get_artifact, put_artifact
from app.features.posts.models import PostTranslation
from app.shared.enums import AudioStatus
from app.shared.segmentation import segments_of

log = get_logger(__name__)

#: Сколько знаков отпечатка идёт в имя файла и в адрес ленты меток. Шестнадцать шестнадцатеричных
#: знаков — это 64 бита: столкновение на масштабе блога невозможно.
_KEY_LENGTH: Final = 16


class AudioBuildError(ConflictError):
    """Озвучку собрать не удалось."""

    code = "audio_build_failed"


@dataclass(frozen=True, slots=True)
class BuildResult:
    """Итог сборки: запись о дорожке и решение аудита."""

    audio: PostAudio
    verdict: Verdict
    synthesized: int
    reused: int


class AudioBuilder(Synthesis):
    """Собирает и пересобирает озвучку языковой версии материала."""

    def __init__(
        self,
        session: AsyncSession,
        provider: SpeechProvider | None = None,
        judge: AudioJudge | None = None,
    ) -> None:
        self._session = session
        self._provider = provider or build_provider()
        self._judge = judge

    async def record_for(self, translation_id: "object") -> PostAudio | None:
        """Запись об озвучке перевода вместе с её кусками."""
        found = await self._session.execute(
            select(PostAudio)
            .where(PostAudio.translation_id == translation_id)
            .options(selectinload(PostAudio.segments)),
        )
        return found.scalar_one_or_none()

    async def build(self, translation: PostTranslation, *, force: bool = False) -> BuildResult:
        """Доводит озвучку перевода до состояния, отвечающего его тексту."""
        segments = segments_of(translation.body_html)
        if not segments:
            raise AudioBuildError("В тексте нет помеченных предложений: опубликуйте материал")

        prepared = plan(segments, self._provider)
        fingerprint = track_fingerprint(prepared)
        record = await self.record_for(translation.id)

        if record is None:
            record = PostAudio(
                translation_id=translation.id,
                voice=self._provider.voice,
                model=self._provider.model,
                text_hash=fingerprint,
                # Пустой список, а не умолчание: без него коллекция считается
                # незагруженной, и первое же обращение к ней после записи
                # подняло бы запрос посреди синхронного выражения.
                segments=[],
            )
            self._session.add(record)
        elif record.status == AudioStatus.READY and record.text_hash == fingerprint and not force:
            log.info("audio_up_to_date", translation=str(translation.id))
            return BuildResult(audio=record, verdict=_unchanged(record), synthesized=0, reused=0)

        record.status = AudioStatus.RUNNING
        record.failure = None
        # Запись фиксируется, а не откладывается до конца, и это не про
        # наблюдаемость. Синтез идёт минутами, всё это время база не нужна, а
        # соединение, открытое и молчащее, живёт до первого, кто его закроет:
        # таймаут пула, NAT между контейнерами, перезапуск базы. Один раз так и
        # вышло — статья озвучилась, файл уехал в хранилище, а запись «готово»
        # не легла: `connection is closed`. Открытая транзакция вдобавок держит
        # автоочистку, и держала бы её всю озвучку.
        await self._session.commit()

        try:
            return await self._assemble(record, translation, prepared, fingerprint)
        except Exception as exc:
            await self._mark_failed(record, exc)
            raise

    async def _mark_failed(self, record: PostAudio, exc: Exception) -> None:
        """Записывает причину отказа — в том числе когда сорвалось соединение.

        Сессия после сбоя посреди записи непригодна, пока её не откатили, а
        сам объект мог отвязаться от неё. Поэтому откат и повторное
        присоединение; отказ записать отказ не заменяет собой исходную ошибку
        и наружу не выходит.
        """
        try:
            await self._session.rollback()
            attached = await self._session.merge(record)
            attached.status = AudioStatus.FAILED
            attached.failure = f"{type(exc).__name__}: {exc}"[:2000]
            await self._session.commit()
        except Exception as second:  # noqa: BLE001 — причину знает уже брошенная ошибка
            log.warning("audio_failure_unrecorded", error=type(second).__name__)

    async def _assemble(
        self,
        record: PostAudio,
        translation: PostTranslation,
        prepared: list[Planned],
        fingerprint: str,
    ) -> BuildResult:
        """Синтезирует недостающее, проверяет его и собирает файл."""
        reusable = await self._reusable(record, prepared)
        missing = [item for item in prepared if item.fingerprint not in reusable]
        log.info(
            "audio_build_started",
            translation=str(translation.id),
            segments=len(prepared),
            synthesize=len(missing),
            reuse=len(reusable),
        )

        fresh = await self._synthesize(missing)
        # Кадры, которые слушал судья, и кадры, которые уедут в файл, — одни и
        # те же. Кодировать дважды не только расточительно: два прогона
        # кодировщика сделали бы «проверено» и «опубликовано» разными вещами,
        # пусть и совпадающими по содержимому.
        encoded: dict[str, bytes] = {}
        verdict = await self._vetted(missing, fresh, encoded)
        if not verdict.passed:
            raise AudioBuildError(
                f"Аудит не пройден: {len(verdict.findings)} замечаний из {len(missing)} кусков",
            )

        parts = {
            item.fingerprint: reusable.get(item.fingerprint) or encoded[item.fingerprint]
            for item in prepared
        }
        return await self._publish(
            record,
            translation,
            prepared,
            parts,
            fingerprint=fingerprint,
            verdict=verdict,
            synthesized=len(missing),
        )

    async def _reusable(self, record: PostAudio, prepared: list[Planned]) -> dict[str, bytes]:
        """Куски, которые можно взять из прошлого файла вместо синтеза.

        Прошлый файл скачивается целиком и один раз: он собран из кадров
        постоянного битрейта, поэтому кусок достаётся байтовым срезом без
        раскодирования, а сотня срезов стоит столько же, сколько один.
        """
        # Проверка адреса идёт первой, и не только ради скорости: у записи,
        # заведённой только что, коллекция кусков ещё не загружена, и обращение
        # к ней подняло бы запрос посреди синхронного выражения.
        if record.audio_key is None:
            return {}
        wanted = {item.fingerprint for item in prepared}
        matches = [row for row in record.segments if row.text_hash in wanted]
        if not matches:
            return {}

        previous = await get_artifact(record.audio_key)
        if previous is None:
            log.warning("audio_previous_missing", key=record.audio_key)
            return {}

        reused: dict[str, bytes] = {}
        for row in matches:
            chunk = previous[row.byte_start : row.byte_start + row.byte_length]
            # Срез обязан оказаться целым числом кадров. Если прошлый файл был
            # собран иначе или границы разъехались, повторное использование
            # сдвинуло бы всё, что идёт следом, — лучше переозвучить.
            if len(chunk) == row.byte_length and audio_io.is_frame_aligned(chunk):
                reused[row.text_hash] = chunk
        return reused

    async def _publish(
        self,
        record: PostAudio,
        translation: PostTranslation,
        prepared: list[Planned],
        parts: dict[str, bytes],
        *,
        fingerprint: str,
        verdict: Verdict,
        synthesized: int,
    ) -> BuildResult:
        """Склеивает файл, выкладывает его вместе с лентой меток и пишет запись."""
        track = bytearray()
        rows: list[AudioSegment] = []
        for item in prepared:
            chunk = parts[item.fingerprint]
            start = len(track)
            track.extend(chunk)
            rows.append(
                AudioSegment(
                    ordinal=item.ordinal,
                    start_ms=start // audio_io.FRAME_BYTES * audio_io.FRAME_MS,
                    end_ms=len(track) // audio_io.FRAME_BYTES * audio_io.FRAME_MS,
                    byte_start=start,
                    byte_length=len(chunk),
                    text_hash=item.fingerprint,
                    text=item.segment.text,
                ),
            )

        audio = bytes(track)
        duration = audio_io.frame_count(audio) * audio_io.FRAME_MS
        base = f"audio/{translation.locale.value}/{translation.id}/{fingerprint[:KEY_LENGTH]}"
        await put_artifact(f"{base}.mp3", audio, audio_io.CONTENT_TYPE)

        record.segments.clear()
        record.segments.extend(rows)
        record.status = AudioStatus.READY
        record.voice = self._provider.voice
        record.model = self._provider.model
        record.audio_key = f"{base}.mp3"
        record.duration_ms = duration
        record.size_bytes = len(audio)
        record.segment_count = len(prepared)
        record.text_hash = fingerprint
        record.audit_score = verdict.score
        record.audit_report = verdict.as_report()
        record.failure = None
        record.generated_at = datetime.now(UTC)
        await self._session.flush()

        log.info(
            "audio_ready",
            translation=str(translation.id),
            duration_s=duration // 1000,
            size_kb=len(audio) // 1024,
            audit=round(verdict.score, 3),
        )
        return BuildResult(
            audio=record,
            verdict=verdict,
            synthesized=synthesized,
            reused=len(prepared) - synthesized,
        )


def _unchanged(record: PostAudio) -> Verdict:
    """Решение аудита из прошлой сборки — когда пересобирать нечего.

    Оценка берётся из записи, а замечания не восстанавливаются: разбор лежит
    в базе целиком и читается оттуда, а здесь важно одно — пересборка не
    отменяет вывода, сделанного тогда, когда звук действительно слушали.
    """
    return Verdict(passed=True, score=record.audit_score)
