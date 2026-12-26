"""Граф Leo: узел respond и граф целиком."""

from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.leo.blocks import CiteBlock, TextBlock, ToolBlock
from app.features.leo.graph.builder import build
from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.events import AgentEvent
from app.features.leo.graph.nodes.respond import dedupe, respond
from app.features.leo.graph.state import LeoState, fresh
from app.features.leo.models import Conversation
from app.features.leo.schemas import Citation, TraceStep
from app.shared.enums import Locale
from tests.conftest import make_post
from tests.leo_fakes import ScriptedLLM, answer, wants
from tests.leo_harness import RecordingTool, context, runtime


async def test_respond_orders_trace_answer_and_sources(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    events: list[AgentEvent] = []
    state = LeoState(
        answer="Вот ответ",
        trace=[TraceStep(label="поиск: 1", tool="search_blog")],
        citations=[Citation(slug="stl", title="STL с нуля", meta="Ряды")],
    )

    await respond(state, runtime(context(session, conversation), events))

    outcome = events[-1].outcome
    assert outcome is not None
    kinds = [type(block) for block in outcome.blocks]
    assert kinds[0] is ToolBlock
    assert kinds[-1] is CiteBlock
    assert any(isinstance(b, TextBlock) and b.text == "Вот ответ" for b in outcome.blocks)


async def test_respond_falls_back_when_model_said_nothing(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    events: list[AgentEvent] = []

    update = await respond(LeoState(), runtime(context(session, conversation), events))

    assert "Не удалось собрать ответ" in update["answer"]
    assert events[-1].kind == "outcome"


async def test_respond_falls_back_in_english_locale(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    update = await respond(
        LeoState(),
        runtime(context(session, conversation, locale=Locale.EN)),
    )

    assert update["answer"].startswith("I could not")


def test_dedupe_keeps_first_mention() -> None:
    unique = dedupe(
        [
            Citation(slug="a", title="A"),
            Citation(slug="b", title="B"),
            Citation(slug="a", title="A ещё раз"),
        ],
    )

    assert [c.slug for c in unique] == ["a", "b"]


async def collect(graph: Any, ctx: LeoContext, question: str) -> list[AgentEvent]:
    """Прогоняет граф и собирает события."""
    return [
        event
        async for event in graph.astream(fresh(question), context=ctx, stream_mode="custom")
        if isinstance(event, AgentEvent)
    ]


async def test_graph_answers_without_tools(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    llm = ScriptedLLM([answer("Прямой ответ")])
    events = await collect(build(), context(session, conversation, llm=llm), "Вопрос")

    outcome = events[-1].outcome
    assert outcome is not None
    assert outcome.answer == "Прямой ответ"
    assert outcome.trace == []


async def test_graph_calls_a_tool_and_answers_from_it(
    session: AsyncSession,
    conversation: Conversation,
    author: Any,
) -> None:
    await make_post(session, author, slug="stl", title_ru="STL с нуля")
    tool = RecordingTool()
    llm = ScriptedLLM([wants("search_blog", {"query": "STL"}), answer("Читай STL с нуля")])

    events = await collect(
        build(),
        context(session, conversation, llm=llm, toolbox={"search_blog": tool}),
        "Что почитать про STL?",
    )

    outcome = events[-1].outcome
    assert outcome is not None
    assert tool.calls == [{"query": "STL"}]
    assert outcome.answer == "Читай STL с нуля"
    assert [c.slug for c in outcome.citations] == ["stl"]


async def test_graph_stops_on_a_repeated_call(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Тот же вызов с теми же аргументами дважды подряд — это зацикливание."""
    tool = RecordingTool()
    llm = ScriptedLLM([wants("search_blog", {"query": "STL"}) for _ in range(10)])

    events = await collect(
        build(),
        context(session, conversation, llm=llm, toolbox={"search_blog": tool}),
        "Вопрос",
    )

    outcome = events[-1].outcome
    assert outcome is not None
    # Первый раз инструмент отработал, на второй тот же вызов остановлен.
    assert len(tool.calls) == 1
    assert "повторяется" in outcome.answer


async def test_graph_stops_honestly_on_step_budget(
    session: AsyncSession,
    conversation: Conversation,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Модель просит инструменты бесконечно — граф обязан остановиться сам.

    Запросы разные, поэтому детектор повтора молчит и до предела доходит
    именно счётчик ходов.
    """
    monkeypatch.setattr(settings, "leo_max_tool_iterations", 3)
    tool = RecordingTool()
    llm = ScriptedLLM([wants("search_blog", {"query": f"тема {n}"}) for n in range(10)])

    events = await collect(
        build(),
        context(session, conversation, llm=llm, toolbox={"search_blog": tool}),
        "Вопрос",
    )

    outcome = events[-1].outcome
    assert outcome is not None
    # Три хода модели, между ними два исполнения: последний ход бюджета уже
    # не получает.
    assert len(tool.calls) == 2
    assert "запас ходов" in outcome.answer
