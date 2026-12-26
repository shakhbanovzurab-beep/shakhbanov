"""Сборка озвучки: кадры и арифметика времени."""

import io
import wave

import pytest

from app.features.audio import audio_io
from tests.audio_pipeline.audio_fakes import _tone


def test_frames_are_exact_and_aligned() -> None:
    """Кадр — 192 байта и 24 мс: на этом держатся все метки времени."""
    encoded = audio_io.encode(audio_io.silence(1000))
    assert len(encoded) % audio_io.FRAME_BYTES == 0
    assert audio_io.is_frame_aligned(encoded)
    assert audio_io.frame_count(encoded) * audio_io.FRAME_MS >= 1000


def test_concatenated_frames_add_up() -> None:
    """Склейка кусков не теряет и не добавляет кадров."""
    left, right = audio_io.encode(_tone(500)), audio_io.encode(_tone(700))
    joined = left + right
    assert audio_io.frame_count(joined) == audio_io.frame_count(left) + audio_io.frame_count(right)
    assert audio_io.is_frame_aligned(joined)


def test_truncated_chunk_is_rejected() -> None:
    """Обрезанный кусок нельзя склеивать: он сдвинул бы всё последующее."""
    assert not audio_io.is_frame_aligned(audio_io.encode(_tone(500))[:-7])


def test_wav_container_is_unwrapped() -> None:
    """Провайдер вправе прислать WAV вместо голых отсчётов."""
    raw = _tone(200)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as container:
        container.setnchannels(1)
        container.setsampwidth(2)
        container.setframerate(audio_io.SAMPLE_RATE)
        container.writeframes(raw)
    assert audio_io.pcm_from_reply(buffer.getvalue(), "audio/wav") == raw


def test_rate_in_mime_type_is_respected() -> None:
    """Частота из типа содержимого приводит поток к рабочей."""
    half = audio_io.pcm_from_reply(_tone(200), "audio/L16;codec=pcm;rate=12000")
    assert audio_io.duration_ms(half) == pytest.approx(400, abs=2)


def test_empty_reply_is_an_error() -> None:
    with pytest.raises(audio_io.AudioFormatError):
        audio_io.pcm_from_reply(b"", "audio/L16;rate=24000")
