"""Сборка озвучки: аудит готовых кусков и выборка для судьи."""

import pytest

from app.core.config import settings
from app.features.audio import audio_io
from app.features.audio.audit import (
    AudioJudge,
    Piece,
    _sampled,
    audit,
    normalize,
    screen,
    similarity,
)
from tests.audio_pipeline.audio_fakes import _LEAD_SILENCE_MS, SilentJudge, _tone


def test_silence_is_caught() -> None:
    piece = Piece(
        ordinal=0, text="Фраза достаточной длины для проверки.", pcm=audio_io.silence(2000), mp3=b""
    )
    assert [item.kind for item in screen([piece])] == ["silent"]


def test_clipped_head_is_caught() -> None:
    """Звук с первого отсчёта — обрыв начала, тот самый, что съедает первую букву."""
    piece = Piece(
        ordinal=0,
        text="Фраза достаточной длины, чтобы её вообще проверяли по скорости.",
        pcm=_tone(4000),
        mp3=b"",
    )
    assert "head_clipped" in {item.kind for item in screen([piece])}


def test_rate_outlier_is_caught() -> None:
    """Норма берётся из самой статьи, а не из константы под один язык."""
    normal = [
        Piece(
            ordinal=index,
            text="Фраза ровно такой длины, какую диктор читает за отведённое время.",
            pcm=audio_io.silence(_LEAD_SILENCE_MS) + _tone(4200),
            mp3=b"",
        )
        for index in range(6)
    ]
    # Тот же текст, но вчетверо короче по звуку: фраза оборвана на середине.
    cut = Piece(
        ordinal=6, text=normal[0].text, pcm=audio_io.silence(_LEAD_SILENCE_MS) + _tone(900), mp3=b""
    )
    kinds = {item.ordinal: item.kind for item in screen([*normal, cut])}
    assert kinds.get(6) in {"rate_off", "rate_absurd"}
    assert all(index not in kinds for index in range(6))


def test_similarity_ignores_punctuation_and_yo() -> None:
    """Расшифровка не обязана совпадать по запятым и «ё»."""
    assert similarity("ещё раз, и ещё", "Еще раз и еще!") == pytest.approx(1.0)
    assert normalize("Всё — хорошо.") == "все хорошо"


async def test_judge_catches_a_wrong_word() -> None:
    """Подмена слова не видна в форме сигнала — её ловит только судья."""

    class WrongJudge(AudioJudge):
        async def transcribe(self, mp3: bytes) -> str | None:
            del mp3
            return "совершенно посторонний текст, не имеющий отношения к делу"

    piece = Piece(
        ordinal=0,
        text="Лебон делит народы на высшие и низшие и пишет с позиции высших.",
        pcm=audio_io.silence(_LEAD_SILENCE_MS) + _tone(4200),
        mp3=audio_io.encode(_tone(100)),
    )
    verdict = await audit([piece], WrongJudge())
    assert not verdict.passed
    assert [item.kind for item in verdict.findings] == ["mismatch"]


async def test_unreachable_judge_does_not_fail_the_track() -> None:
    """Сбой стороннего сервиса не снимает статью с публикации."""
    piece = Piece(
        ordinal=0,
        text="Фраза ровно такой длины, какую диктор читает за отведённое время.",
        pcm=audio_io.silence(_LEAD_SILENCE_MS) + _tone(4200),
        mp3=audio_io.encode(_tone(100)),
    )
    verdict = await audit([piece], SilentJudge())
    assert verdict.passed
    assert verdict.findings == []


def _dummy(count: int) -> list[Piece]:
    """Ровно столько кусков, сколько нужно выборке; звук ей не важен."""
    return [Piece(ordinal=index, text="фраза", pcm=b"", mp3=b"") for index in range(count)]


def test_judge_always_listens_to_the_first_piece() -> None:
    """В первом куске слышно зачитанное вслух служебное указание."""
    chosen = {piece.ordinal for piece in _sampled(_dummy(200), set())}
    assert 0 in chosen


def test_judge_listens_to_everything_suspicious() -> None:
    suspicious = {7, 42, 199}
    chosen = {piece.ordinal for piece in _sampled(_dummy(200), suspicious)}
    assert suspicious <= chosen


def test_sample_covers_the_whole_article() -> None:
    """Выборка не жмётся к началу: синтез портится как раз в хвосте.

    Проход с начала до заполнения квоты давал бы ровно такой перекос — и
    пропускал бы то место, где провайдер упирается в пределы частоты.
    """
    pieces = _dummy(300)
    tail_hits = 0
    for _ in range(20):
        chosen = {piece.ordinal for piece in _sampled(pieces, set())}
        # Квота — доля от всей статьи; вместе с первым куском не больше.
        assert len(chosen) <= round(300 * settings.audio_judge_sample_rate) + 1
        if any(ordinal > 200 for ordinal in chosen):
            tail_hits += 1
    assert tail_hits == 20
