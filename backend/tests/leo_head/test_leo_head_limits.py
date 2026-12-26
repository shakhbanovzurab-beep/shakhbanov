"""Голова агента: отпечатки и повторы, каждый предел со своей причиной."""

from typing import Any

import pytest

from app.features.leo.graph import limits
from app.features.leo.graph.state import Attempt, LeoState
from app.shared.enums import Locale


def test_signature_separates_different_arguments() -> None:
    """«Запусти b1» и «запусти b2» — разные действия."""
    first = limits.signature("run_block", {"block_id": "b1"})
    second = limits.signature("run_block", {"block_id": "b2"})

    assert first != second
    assert first == limits.signature("run_block", {"block_id": "b1"})


def test_code_hash_ignores_trailing_spaces() -> None:
    """Пробелы по краям строк не делают попытку новой."""
    assert limits.code_hash("SELECT 1  \n") == limits.code_hash("SELECT 1")


def test_a_failed_attempt_is_remembered() -> None:
    tried = Attempt(code_hash=limits.code_hash("SELECT 1"), block_id="b1", ok=False)
    state = LeoState(attempts=[tried])

    assert limits.already_tried(state, tried) is True
    # Успешная попытка повтору не мешает: переспросить результат законно.
    assert (
        limits.already_tried(LeoState(attempts=[tried.model_copy(update={"ok": True})]), tried)
        is False
    )


def test_a_failed_attempt_in_another_block_is_a_different_attempt() -> None:
    state = LeoState(attempts=[Attempt(code_hash="abc", block_id="b1", ok=False)])

    assert limits.already_tried(state, Attempt(code_hash="abc", block_id="b2", ok=False)) is False


def test_repeated_call_needs_the_whole_set_to_match() -> None:
    state = LeoState(last_calls=["a", "b"])

    assert limits.repeated_call(state, ["a", "b"]) is True
    assert limits.repeated_call(state, ["a"]) is False
    assert limits.repeated_call(state, []) is False


# --- Каждый предел со своей причиной -------------------------------------


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("debug_rounds", 99, "debug_budget"),
        ("failures_in_row", 99, "failure_streak"),
        ("runs", 999, "run_budget"),
        ("steps", 999, "step_budget"),
        ("prompt_tokens", 10**9, "token_budget"),
        ("cost_usd", 10**6, "cost_budget"),
    ],
)
def test_each_limit_names_itself(field: str, value: Any, reason: str) -> None:
    """Достигнутый предел — остановка с объяснением, а не «кончился бюджет»."""
    assert limits.exhausted(LeoState(**{field: value}), elapsed=0.0) == reason


def test_time_is_a_limit_too() -> None:
    assert limits.exhausted(LeoState(), elapsed=10**6) == "time_budget"


def test_nothing_is_exhausted_at_the_start() -> None:
    assert limits.exhausted(LeoState(), elapsed=0.0) is None


def test_every_reason_can_be_explained_to_a_reader() -> None:
    """Причина без человеческого названия доедет до читателя кодом."""
    for reason in limits.REASONS:
        assert limits.explain(reason, Locale.RU) != reason
