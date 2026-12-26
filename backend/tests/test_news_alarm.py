"""Сторож шагов: серия падений доходит до человека, одиночный сбой — нет."""

import pytest

from app.features.news import alarm


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Сообщения человеку вместо Telegram."""
    box: list[str] = []

    async def _deliver(text: str) -> None:
        box.append(text)

    monkeypatch.setattr(alarm, "deliver", _deliver)
    return box


async def test_a_single_failure_wakes_nobody(sent: list[str]) -> None:
    """Чужой сайт ответил не вовремя — не повод будить человека."""
    await alarm.failed("judge", RuntimeError("сбой"))
    await alarm.failed("judge", RuntimeError("сбой"))
    assert sent == []


async def test_a_streak_reaches_the_human(sent: list[str]) -> None:
    """Ночь на 13 октября: шаги падали часами, и об этом не знал никто."""
    for _ in range(alarm.STREAK):
        await alarm.failed("judge", RuntimeError("TooManyConnectionsError"))
    assert len(sent) == 1
    assert "judge" in sent[0]
    assert "TooManyConnectionsError" in sent[0]


async def test_the_streak_is_not_repeated_every_run(sent: list[str]) -> None:
    """Напоминание раз в три часа, а не каждые пять минут."""
    for _ in range(alarm.STREAK + alarm.REMIND_EVERY - 1):
        await alarm.failed("write", RuntimeError("сбой"))
    assert len(sent) == 1
    await alarm.failed("write", RuntimeError("сбой"))
    assert len(sent) == 2


async def test_recovery_after_a_streak_is_announced(sent: list[str]) -> None:
    for _ in range(alarm.STREAK):
        await alarm.failed("ingest", RuntimeError("сбой"))
    await alarm.recovered("ingest")
    assert "снова работает" in sent[-1]
    await alarm.recovered("ingest")
    assert len(sent) == 2, "отбой один раз"
