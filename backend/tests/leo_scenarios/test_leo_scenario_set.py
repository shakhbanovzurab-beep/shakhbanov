"""Сценарии Leo: каждый сценарий набора — отдельный тест, и набор покрывает критерии."""

import pytest
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.models import Conversation
from tests.leo_harness import conversation  # noqa: F401
from tests.leo_scenarios.scenario_kit import Scenario, play
from tests.leo_scenarios.scenario_set import SCENARIOS
from tests.test_leo_checkpoint import checkpoint_dsn, saver  # noqa: F401


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda item: item.name)
async def test_scenario(
    scenario: Scenario,
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: AsyncPostgresSaver,  # noqa: F811
) -> None:
    """Один сценарий из набора."""
    outcome = await play(scenario, session, conversation, saver)

    assert outcome is not None, f"{scenario.name}: ход не дошёл до ответа"
    assert scenario.expect(outcome), (
        f"{scenario.name} — не выполнено: {scenario.why}\n"
        f"шаги: {[step.tool for step in outcome.trace]}\n"
        f"остановка: {outcome.stop_reason}\nответ: {outcome.answer[:200]}"
    )


def test_the_set_covers_the_acceptance_criteria() -> None:
    """Набор обязан покрывать критерии, а не расти произвольно.

    Доля успеха считается по прогону выше: каждый сценарий — отдельный тест, и
    красный среди них и есть просевшая доля.
    """
    covered = {scenario.why.split(" — ")[0] for scenario in SCENARIOS}

    assert {
        "§15.1",
        "§15.2",
        "§15.4",
        "§15.6",
        "§15.7",
        "§13",
        "§6",
        "§5.F",
        "§11",
        "§4.2",
    } <= covered
