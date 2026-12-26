"""Работа со звуком: разбор ответа синтезатора, паузы, сборка MP3.

Весь слой держится на одном свойстве выбранного формата. MP3 с постоянным
битрейтом 64 кбит/с при частоте 24 кГц — это MPEG-2 Layer III, где кадр несёт
ровно 576 отсчётов, то есть 24 миллисекунды, и занимает ровно
`72 × 64000 / 24000 = 192` байта без единого байта выравнивания. Значит файл,
собранный склейкой кадров, имеет точную и линейную связь между байтом и
временем: длительность — это число кадров, а перемотка на секунду — это сдвиг
на 8000 байт, одинаково у любого проигрывателя.

Отсюда всё остальное. Метки предложений считаются арифметикой, а не
измерением, и потому не плывут. Кусок звука вырезается из готового файла
байтовым срезом без раскодирования. Пересборка после правки текста берёт
неизменившиеся предложения из прошлого файла и синтезирует только новые.

Склейка отдельно закодированных кусков добавляет между ними около полусотни
миллисекунд тишины — задержка кодировщика в начале и добивка кадра в конце.
Для музыки это дефект, ради обхода которого существуют gapless-заголовки; для
чтения вслух это ровно то, что нужно, — пауза между фразами.
"""

import io
import re
import wave
from typing import Final

import lameenc
import numpy as np

from app.core.errors import DomainError

#: Частота дискретизации дорожки. Столько отдаёт Gemini TTS, и столько же
#: достаточно речи: полоса до 12 кГц покрывает разборчивость целиком.
SAMPLE_RATE: Final = 24_000
BIT_RATE_KBPS: Final = 64
#: Отсчётов в кадре MPEG-2 Layer III.
FRAME_SAMPLES: Final = 576
FRAME_MS: Final = FRAME_SAMPLES * 1000 // SAMPLE_RATE
FRAME_BYTES: Final = 72 * BIT_RATE_KBPS * 1000 // SAMPLE_RATE
CONTENT_TYPE: Final = "audio/mpeg"

#: Байт на отсчёт: 16 бит, один канал.
_BYTES_PER_SAMPLE: Final = 2
_FULL_SCALE: Final = 32_768.0
#: Кадр начинается синхрословом: байт 0xFF и три старших бита следующего.
_SYNC_BYTE: Final = 0xFF
_SYNC_MASK: Final = 0xE0

_RATE_IN_MIME_RE: Final = re.compile(r"rate=(\d+)")
_CHANNELS_IN_MIME_RE: Final = re.compile(r"channels=(\d+)")


class AudioFormatError(DomainError):
    """Синтезатор вернул звук, который нечем разобрать."""

    status_code = 502
    code = "audio_format"


def _resampled(pcm: bytes, source_rate: int) -> bytes:
    """Приводит поток к рабочей частоте линейной интерполяцией.

    Простейший метод здесь уместен: он применяется только когда провайдер
    отдал не ту частоту, о которой договаривались, то есть в случае, который
    обычно не наступает. Городить полосовой фильтр ради аварийной ветки —
    значит поддерживать код, который никто не слушает.
    """
    if source_rate == SAMPLE_RATE:
        return pcm
    samples = np.frombuffer(pcm, dtype="<i2")
    if samples.size == 0:
        return pcm
    length = max(1, round(samples.size * SAMPLE_RATE / source_rate))
    source = np.linspace(0.0, samples.size - 1, num=length)
    resampled = np.interp(source, np.arange(samples.size), samples.astype(np.float32))
    return resampled.astype("<i2").tobytes()


def pcm_from_reply(payload: bytes, mime_type: str) -> bytes:
    """Достаёт моно-PCM 16 бит из того, что прислал синтезатор.

    Провайдеры отдают либо голые отсчёты с частотой и числом каналов в
    параметрах типа содержимого (`audio/pcm` с `rate` и `channels`), либо
    контейнер WAV с той же начинкой. Разница между ними — сорок четыре байта заголовка, и
    принимать надо оба: иначе смена провайдера означает правку разбора.
    """
    if payload[:4] == b"RIFF":
        try:
            with wave.open(io.BytesIO(payload), "rb") as container:
                if container.getsampwidth() != _BYTES_PER_SAMPLE:
                    raise AudioFormatError("Ожидался звук в 16 бит")
                frames = container.readframes(container.getnframes())
                rate = container.getframerate()
                channels = container.getnchannels()
        except wave.Error as exc:
            raise AudioFormatError(f"Контейнер WAV не читается: {exc}") from exc
    else:
        frames = payload
        rate = int(match.group(1)) if (match := _RATE_IN_MIME_RE.search(mime_type)) else SAMPLE_RATE
        found = _CHANNELS_IN_MIME_RE.search(mime_type)
        channels = int(found.group(1)) if found else 1

    if not frames:
        raise AudioFormatError("Синтезатор вернул пустой звук")
    if channels != 1:
        # Сведение в моно, а не отказ: стерео от TTS — это один голос,
        # продублированный в оба канала, и терять из-за него дорожку глупо.
        stereo = np.frombuffer(frames, dtype="<i2").reshape(-1, channels)
        frames = stereo.mean(axis=1).astype("<i2").tobytes()
    return _resampled(frames, rate)


def silence(duration_ms: int) -> bytes:
    """Тишина заданной длины в том же формате, что и речь."""
    return b"\x00" * (duration_ms * SAMPLE_RATE // 1000 * _BYTES_PER_SAMPLE)


def duration_ms(pcm: bytes) -> int:
    """Длительность потока отсчётов в миллисекундах."""
    return len(pcm) // _BYTES_PER_SAMPLE * 1000 // SAMPLE_RATE


def loudness(pcm: bytes) -> float:
    """Среднеквадратичный уровень потока, 0.0-1.0."""
    if not pcm:
        return 0.0
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / _FULL_SCALE
    return float(np.sqrt(np.mean(np.square(samples))))


def head_loudness(pcm: bytes, window_ms: int) -> float:
    """Уровень в самом начале потока.

    Нужен затем, что исправная озвучка начинается с тишины: голос вступает
    через десятки миллисекунд после начала файла. Звук, идущий с первого
    отсчёта на полной громкости, — признак обрыва начала, того самого, из-за
    которого у фразы пропадает первая буква.
    """
    return loudness(pcm[: window_ms * SAMPLE_RATE // 1000 * _BYTES_PER_SAMPLE])


def encode(pcm: bytes) -> bytes:
    """Кодирует поток отсчётов в кадры MP3 постоянного битрейта.

    `silence()` кодировщика убирает заголовочный кадр Xing: он описывает файл
    целиком, а здесь кодируется кусок, и в склейке таких заголовков оказалось
    бы по одному на предложение — проигрыватель прочитал бы первый и объявил
    длительность одной фразы длительностью всей статьи.
    """
    encoder = lameenc.Encoder()
    encoder.set_bit_rate(BIT_RATE_KBPS)
    encoder.set_in_sample_rate(SAMPLE_RATE)
    encoder.set_channels(1)
    encoder.set_quality(2)
    encoder.silence()
    return bytes(encoder.encode(pcm)) + bytes(encoder.flush())


def frame_count(mp3: bytes) -> int:
    """Сколько кадров в куске. Длительность куска — это они, умноженные на 24 мс."""
    return len(mp3) // FRAME_BYTES


def is_frame_aligned(mp3: bytes) -> bool:
    """Состоит ли кусок из целых кадров постоянного битрейта.

    Проверяется перед склейкой. Кусок, не выровненный по кадру, сдвинул бы всё
    последующее: метки времени считаются арифметикой от числа кадров, и файл,
    где эта арифметика неверна, рассинхронизирует подсветку целиком — молча и
    тем сильнее, чем дальше от начала.
    """
    if not mp3 or len(mp3) % FRAME_BYTES:
        return False
    return all(
        mp3[offset] == _SYNC_BYTE and mp3[offset + 1] & _SYNC_MASK == _SYNC_MASK
        for offset in range(0, len(mp3), FRAME_BYTES)
    )
