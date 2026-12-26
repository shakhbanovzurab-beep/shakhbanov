"""Граф Leo: узлы act и execute — вызов инструментов."""

from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.leo.graph.events import AgentEvent
from app.features.leo.graph.nodes.act import act
from app.features.leo.graph.nodes.execute import execute, run_tool
from app.features.leo.graph.state import LeoState, ToolRequest
from app.features.leo.models import Conversation
from app.features.leo.tools import ToolResult
from tests.leo_harness import BrokenTool, RecordingTool, context, runtime, texts


async def test_act_sends_a_wordy_answer_to_verification(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Пути к ответу мимо `verify` нет: иначе «готово» уедет без доказательств."""
    command = await act(LeoState(answer="Ответ"), runtime(context(session, conversation)))

    assert command.goto == "verify"
    assert command.update == {"answering": True}


async def test_act_announces_every_tool_before_running_it(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    events: list[AgentEvent] = []
    state = LeoState(
        steps=1,
        pending=[
            ToolRequest(call_id="1", name="search_blog"),
            ToolRequest(call_id="2", name="unknown_tool"),
        ],
    )

    command = await act(
        state,
        runtime(context(session, conversation, toolbox={"search_blog": RecordingTool()}), events),
    )

    assert command.goto == "execute"
    # У известного инструмента показывается его строка, у неизвестного — имя:
    # промолчать нельзя, пауза должна быть объяснена в любом случае.
    assert texts(events, "step") == ["Ищу по блогу…", "unknown_tool"]


async def test_act_stops_when_step_budget_is_spent(
    session: AsyncSession,
    conversation: Conversation,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "leo_max_tool_iterations", 2)
    tool = RecordingTool()
    state = LeoState(steps=2, pending=[ToolRequest(call_id="1", name="search_blog")])

    command = await act(
        state,
        runtime(context(session, conversation, toolbox={"search_blog": tool})),
    )

    assert command.goto == "verify"
    assert command.update is not None
    assert command.update["stop_reason"] == "step_budget"
    assert command.update["pending"] == []
    # Ход, на который не осталось бюджета, не начинают: инструмент не звали.
    assert tool.calls == []


# --- Узел execute ---


async def test_execute_runs_tools_and_returns_results_to_the_model(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    tool = RecordingTool()
    events: list[AgentEvent] = []
    state = LeoState(
        messages=[{"role": "user", "content": "Вопрос"}],
        pending=[ToolRequest(call_id="call-1", name="search_blog", arguments={"query": "STL"})],
    )

    update = await execute(
        state,
        runtime(context(session, conversation, toolbox={"search_blog": tool}), events),
    )

    assert tool.calls == [{"query": "STL"}]
    assert update["messages"][-1] == {
        "role": "tool",
        "tool_call_id": "call-1",
        "content": "Нашлось: STL",
    }
    assert [step.label for step in update["trace"]] == ["поиск «STL»: 1"]
    assert [c.slug for c in update["citations"]] == ["stl"]
    assert update["pending"] == []
    assert texts(events, "step") == ["поиск «STL»: 1"]


async def test_execute_keeps_request_order(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Порядок трассы — порядок запроса, а не порядок готовности."""

    class Slow(RecordingTool):
        name = "slow"

        async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
            import asyncio

            await asyncio.sleep(0.02)
            return await super().run(session, arguments)

    slow, fast = Slow(), RecordingTool()
    state = LeoState(
        pending=[
            ToolRequest(call_id="1", name="slow"),
            ToolRequest(call_id="2", name="search_blog"),
        ],
    )

    update = await execute(
        state,
        runtime(context(session, conversation, toolbox={"slow": slow, "search_blog": fast})),
    )

    assert [m["tool_call_id"] for m in update["messages"]] == ["1", "2"]


async def test_execute_survives_a_broken_tool(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    state = LeoState(pending=[ToolRequest(call_id="1", name="broken")])

    update = await execute(
        state,
        runtime(context(session, conversation, toolbox={"broken": BrokenTool()})),
    )

    assert update["trace"][0].is_error is True
    assert "Ошибка" in update["trace"][0].label
    assert "ошибкой" in update["messages"][0]["content"]


async def test_run_tool_reports_unknown_tool(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    content, step, citations = await run_tool(
        context(session, conversation),
        ToolRequest(call_id="1", name="нет-такого"),
    )

    assert "недоступен" in content
    assert step.is_error is True
    assert citations == []
