"""План озвучки: куски статьи с паузами и отпечатками, по которым видно, что переозвучивать."""

import hashlib
from dataclasses import dataclass

from app.core.config import settings
from app.features.audio.tts import SpeechProvider
from app.shared.segmentation import Segment


@dataclass(frozen=True, slots=True)
class Planned:
    """Кусок, приготовленный к синтезу: текст, пауза после него и отпечаток."""

    segment: Segment
    pause_ms: int
    fingerprint: str

    @property
    def ordinal(self) -> int:
        """Номер куска в тексте."""
        return self.segment.index


def _pause_for(segment: Segment) -> int:
    """Пауза после куска.

    Она принадлежит своему куску, а не промежутку между кусками. Иначе
    подсветка снималась бы с фразы, едва та договорена, и мигала бы в тишине
    перед следующей — на каждой точке в статье.
    """
    if segment.is_heading:
        return settings.audio_pause_heading_ms
    if segment.closes_block:
        return settings.audio_pause_paragraph_ms
    return settings.audio_pause_sentence_ms


def _digest(*parts: str) -> str:
    """Отпечаток набора строк.

    Разделитель — символ, которого в тексте статьи быть не может: без него
    «а» + «бв» и «аб» + «в» дали бы один отпечаток, то есть разные куски
    считались бы одним и тем же.
    """
    return hashlib.sha256("\x00".join(parts).encode()).hexdigest()


def plan(segments: list[Segment], provider: SpeechProvider) -> list[Planned]:
    """Приводит куски текста к заданию на синтез.

    В отпечаток входит не только текст: голос, модель, пауза и указание о
    манере чтения меняют звук при том же тексте. Кусок, переехавший из абзаца
    в конец абзаца, звучит иначе — и обязан быть переозвучен.
    """
    prepared: list[Planned] = []
    for segment in segments:
        pause = _pause_for(segment)
        prepared.append(
            Planned(
                segment=segment,
                pause_ms=pause,
                fingerprint=_digest(
                    provider.model,
                    provider.voice,
                    settings.audio_style_prompt,
                    str(pause),
                    segment.text,
                ),
            ),
        )
    return prepared


def track_fingerprint(prepared: list[Planned]) -> str:
    """Отпечаток дорожки целиком: по нему видно, что текст под звуком изменился."""
    return _digest(*(item.fingerprint for item in prepared))
