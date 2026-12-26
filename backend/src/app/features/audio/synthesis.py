"""Синтез недостающих кусков и аудит готовых: судья слушает, неудачное озвучивается заново."""

import asyncio

from app.core.config import settings
from app.core.logging import get_logger
from app.features.audio import audio_io
from app.features.audio.audit import AudioJudge, Piece, Verdict, audit
from app.features.audio.planning import Planned
from app.features.audio.tts import Clip, SpeechProvider

log = get_logger(__name__)


class Synthesis:
    """Озвучивает куски и не пропускает их без аудита."""

    _provider: SpeechProvider
    _judge: AudioJudge | None

    @staticmethod
    def _heard(
        items: list[Planned],
        fresh: dict[str, Clip],
        encoded: dict[str, bytes],
    ) -> list[Piece]:
        """Готовит свежие куски к прослушиванию: текст, отсчёты и кадры.

        Кадры заодно запоминаются: из них же собирается файл, и повторное
        кодирование здесь было бы работой ради того же результата.
        """
        pieces: list[Piece] = []
        for item in items:
            clip = fresh[item.fingerprint]
            encoded[item.fingerprint] = _encoded(clip, item.pause_ms)
            pieces.append(
                Piece(
                    ordinal=item.ordinal,
                    text=item.segment.text,
                    pcm=clip.pcm,
                    mp3=encoded[item.fingerprint],
                ),
            )
        return pieces

    async def _vetted(
        self,
        missing: list[Planned],
        fresh: dict[str, Clip],
        encoded: dict[str, bytes],
    ) -> Verdict:
        """Проверяет свежий звук и переозвучивает то, что проверку не прошло.

        Повторная попытка здесь не формальность, а то, ради чего аудит вообще
        имеет смысл. Дефект синтеза случаен: модель проглатывает начало фразы
        или добавляет от себя слово — на одном куске из сотни, — и та же
        фраза со второй попытки выходит целой. Без переозвучки выбор был бы
        между «выпустить статью с проглоченными словами» и «не выпускать
        вовсе»; с ней плохой кусок просто переделывается.

        Слушается на повторном круге каждый кусок, а не выборка: эти уже один
        раз не прошли, и доверять им по жребию нечего.
        """
        if not missing:
            # Синтезировать нечего — и это не редкость: удаление абзаца
            # сдвигает номера, но не меняет ни одной оставшейся фразы, и
            # пересборка целиком собирается из прошлого файла. Проверять
            # здесь нечего: звук тот же, что уже прошёл аудит.
            return Verdict(passed=True, score=1.0)

        verdict = await audit(self._heard(missing, fresh, encoded), self._judge)
        listened, transcribed = verdict.listened, verdict.transcribed
        remaining = verdict.findings

        for attempt in range(settings.audio_audit_retries):
            broken = {finding.ordinal for finding in remaining}
            if not broken:
                break
            again = [item for item in missing if item.ordinal in broken]
            log.info("audio_retake", attempt=attempt + 1, pieces=sorted(broken))
            fresh.update(await self._synthesize(again))
            round_verdict = await audit(
                self._heard(again, fresh, encoded),
                self._judge,
                suspect_all=True,
            )
            listened += round_verdict.listened
            transcribed += round_verdict.transcribed
            remaining = round_verdict.findings

        return Verdict(
            passed=len(remaining) <= len(missing) * settings.audio_audit_max_failures,
            score=1.0 - len(remaining) / len(missing) if missing else 1.0,
            findings=remaining,
            listened=listened,
            transcribed=transcribed,
        )

    async def _synthesize(self, missing: list[Planned]) -> dict[str, Clip]:
        """Озвучивает недостающие куски, не больше нескольких одновременно."""
        if not missing:
            return {}
        gate = asyncio.Semaphore(max(1, settings.audio_concurrency))

        async def one(item: Planned) -> tuple[str, Clip]:
            async with gate:
                return item.fingerprint, await self._provider.speak(item.segment.text)

        done = await asyncio.gather(*(one(item) for item in missing))
        return dict(done)


def _encoded(clip: Clip, pause_ms: int) -> bytes:
    """Кодирует фразу вместе с паузой после неё в кадры MP3."""
    return audio_io.encode(clip.pcm + audio_io.silence(pause_ms))
