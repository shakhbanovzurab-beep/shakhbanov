"""Голос и судья понарошку: тон вместо речи, предсказуемая длительность."""

import array
import math

from app.features.audio import audio_io
from app.features.audio.audit import AudioJudge
from app.features.audio.tts import Clip

#: Скорость выдуманного диктора: знаков в секунду.
_CHARS_PER_SECOND = 15.0
#: Тишина в начале каждой фразы — как у настоящего синтезатора.
_LEAD_SILENCE_MS = 40

BODY = (
    "Первый абзац материала, написанный достаточно длинной фразой. "
    "Вторая фраза первого абзаца, тоже вполне достаточной длины.\n\n"
    "## Раздел про озвучку\n\n"
    "Третий кусок живёт во втором абзаце и тоже достаточно длинный.\n\n"
    "Четвёртый кусок закрывает материал и по длине не уступает прочим.\n"
)


def _tone(duration_ms: int, frequency: float = 180.0) -> bytes:
    """Отсчёты синусоиды: не тишина, но и не шум."""
    count = int(audio_io.SAMPLE_RATE * duration_ms / 1000)
    wave_form = array.array(
        "h",
        (
            int(9000 * math.sin(2 * math.pi * frequency * index / audio_io.SAMPLE_RATE))
            for index in range(count)
        ),
    )
    return wave_form.tobytes()


class FakeVoice:
    """Синтезатор без сети: длительность выводится из длины текста."""

    model = "fake-tts"
    voice = "Charon"

    def __init__(self) -> None:
        self.spoken: list[str] = []

    async def speak(self, text: str) -> Clip:
        """Озвучивает фразу ровно с той скоростью, которую объявил."""
        self.spoken.append(text)
        speech = int(len(text) / _CHARS_PER_SECOND * 1000)
        return Clip(
            pcm=audio_io.silence(_LEAD_SILENCE_MS) + _tone(speech),
            model=self.model,
            voice=self.voice,
        )


class SilentJudge(AudioJudge):
    """Судья, до которого не дозвонились: замечаний не выносит."""

    async def transcribe(self, mp3: bytes) -> str | None:
        """Недоступность судьи — не брак озвучки."""
        del mp3
        return None


class FlakyVoice(FakeVoice):
    """Синтезатор, который на выбранной фразе срывается — но только однажды.

    Такой и есть настоящий дефект синтеза: он случаен и не воспроизводится.
    Модель глотает начало фразы или добавляет слово от себя на одном куске из
    сотни, а та же фраза со второй попытки выходит целой.
    """

    def __init__(self, broken: str, *, forever: bool = False) -> None:
        super().__init__()
        self._broken = broken
        self._forever = forever

    async def speak(self, text: str) -> Clip:
        """Немой ответ на первой попытке; дальше — как обычно."""
        first = text not in self.spoken
        clip = await super().speak(text)
        if self._broken in text and (first or self._forever):
            return Clip(pcm=audio_io.silence(3000), model=clip.model, voice=clip.voice)
        return clip
