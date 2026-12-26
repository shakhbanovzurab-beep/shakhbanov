"""Голова агента: план — разбор, показ, стоящий на месте и живой план."""

from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.leo.graph import limits
from app.features.leo.graph.builder import build
from app.features.leo.graph.nodes.plan import MAX_STEPS, parse, plan
from app.features.leo.graph.nodes.verify import recoverable
from app.features.leo.graph.state import LeoState, PlanStep
from app.features.leo.llm import LLMUnavailableError
from app.features.leo.models import Conversation
from tests.leo_fakes import ScriptedLLM, answer
from tests.leo_harness import context, runtime, texts
from tests.test_leo_perception import page


def test_plan_parsing_strips_numbering() -> None:
    steps = parse("1. Прочитать условие\n2) Написать запрос\n- Запустить")

    assert [step.text for step in steps] == ["Прочитать условие", "Написать запрос", "Запустить"]
    assert steps[0].status == "active"


def test_plan_is_capped() -> None:
    assert len(parse("\n".join(f"шаг {n}" for n in range(20)))) == MAX_STEPS


def test_plan_ignores_empty_lines() -> None:
    assert len(parse("Первый\n\n\nВторой\n")) == 2


async def test_plan_is_skipped_without_blocks_to_act_on(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Вопрос со страницы без блоков решается поиском — план ему не нужен."""
    llm = ScriptedLLM([answer("1. Не должно понадобиться")])

    update = await plan(
        LeoState(question="Где почитать?"), runtime(context(session, conversation, llm=llm))
    )

    assert update == {"plan": []}
    assert llm.calls == []


async def test_plan_is_shown_to_the_reader(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    events: list[Any] = []
    llm = ScriptedLLM([answer("Прочитать условие\nНаписать запрос")])

    update = await plan(
        LeoState(question="Реши задание", page=page()),
        runtime(context(session, conversation, llm=llm), events),
    )

    assert [step.text for step in update["plan"]] == ["Прочитать условие", "Написать запрос"]
    assert texts(events, "step") == ["1. Прочитать условие", "2. Написать запрос"]


async def test_a_broken_planner_does_not_break_the_turn(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Отказать читателю из-за неудавшегося вспомогательного вызова несоразмерно."""

    class Broken(ScriptedLLM):
        async def stream(self, messages: list[dict[str, Any]], **kwargs: Any) -> Any:
            del messages, kwargs
            raise LLMUnavailableError("провайдер лёг")
            yield  # pragma: no cover — генератор без единого элемента

    update = await plan(
        LeoState(question="Реши", page=page()),
        runtime(context(session, conversation, llm=Broken([]))),
    )

    assert update == {"plan": []}


def test_a_plan_standing_still_is_stalled() -> None:
    """Считается по ходам, а не по времени: долгий запуск — это работа."""
    state = LeoState(
        plan=[PlanStep(id=1, text="раз", status="active")],
        steps=settings.leo_max_steps_without_progress,
        plan_moved_at=0,
    )

    assert limits.stalled(state) is True


def test_a_moving_plan_is_not_stalled() -> None:
    """Сдвинувшийся шаг обнуляет счёт."""
    state = LeoState(
        plan=[PlanStep(id=1, text="раз", status="active")],
        steps=settings.leo_max_steps_without_progress + 3,
        plan_moved_at=settings.leo_max_steps_without_progress + 1,
    )

    assert limits.stalled(state) is False


def test_without_a_plan_there_is_nothing_to_stall() -> None:
    """Вопрос, отвечаемый словами, плана не заводит — и стоять нечему."""
    assert limits.stalled(LeoState(steps=99)) is False


@pytest.mark.parametrize("reason", ["debug_on_step", "circling", "plan_stalled"])
def test_a_plan_is_replayed_before_giving_up(reason: str) -> None:
    """Упершись в собственный план, агент переигрывает его, а не сдаётся."""
    assert recoverable(LeoState(replans=1), reason) is True


@pytest.mark.parametrize("reason", ["step_budget", "token_budget", "time_budget", "repeat"])
def test_a_spent_budget_is_not_replanned_away(reason: str) -> None:
    """Кончившийся бюджет новым планом не чинится."""
    assert recoverable(LeoState(replans=0), reason) is False


def test_plans_are_not_replayed_forever() -> None:
    """Перебор планов — то же зацикливание, только уровнем выше."""
    assert recoverable(LeoState(replans=settings.leo_max_replans + 1), "plan_stalled") is False


def test_the_graph_can_route_back_to_planning() -> None:
    """Переигранный план — это ребро графа, а не намерение узла.

    `Command` добавляет только динамические рёбра, и объявить их надо явно:
    без `destinations` решение `verify` вернуться к планированию ушло бы в
    пустоту.
    """
    edges = {(edge.source, edge.target) for edge in build().get_graph().edges}

    assert ("verify", "plan") in edges
    assert ("plan", "reason") in edges
