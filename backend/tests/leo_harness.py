"""Оснастка графа Leo: инструменты понарошку, зависимости узлов и подставной `Runtime`.

Общая для наборов Leo: узлы, чекпоинтер, руки, голова, восприятие и устойчивость
агента проверяются на одних и тех же зависимостях.
"""

import time
from typing import Any, ClassVar

import pytest
from langgraph.runtime import Runtime
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.events import AgentEvent
from app.features.leo.i18n import Phrase
from app.features.leo.models import Conversation
from app.features.leo.tools import Tool, ToolResult
from app.shared.enums import Locale
from tests.leo_fakes import ScriptedLLM


class RecordingTool(Tool):
    """Инструмент, который считает свои вызовы."""

    name = "search_blog"
    description = Phrase("Поиск", "Search")
    running_label = Phrase("Ищу по блогу…", "Searching the blog…")
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}

    def __init__(self, locale: Locale = Locale.RU) -> None:
        super().__init__(locale)
        self.calls: list[dict[str, Any]] = []

    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Запоминает вызов и отдаёт постоянный результат."""
        del session
        self.calls.append(arguments)
        return ToolResult(
            content="Нашлось: STL",
            summary="поиск «STL»: 1",
            citations=[{"slug": "stl", "title": "STL с нуля", "meta": "Временные ряды"}],
        )


class BrokenTool(Tool):
    """Инструмент, который падает."""

    name = "broken"
    description = Phrase("Ломается", "Breaks")
    running_label = Phrase("Пробую…", "Trying…")
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}

    def __init__(self, locale: Locale = Locale.RU) -> None:
        super().__init__(locale)

    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Всегда бросает исключение."""
        del session, arguments
        raise RuntimeError("инструмент сломан")


def context(
    session: AsyncSession,
    conversation: Conversation,
    *,
    llm: ScriptedLLM | None = None,
    toolbox: dict[str, Tool] | None = None,
    page_tools: dict[str, Any] | None = None,
    client_tools: dict[str, Any] | None = None,
    locale: Locale = Locale.RU,
) -> LeoContext:
    """Зависимости узлов для теста."""
    return LeoContext(
        session=session,
        llm=llm or ScriptedLLM([]),
        locale=locale,
        toolbox=toolbox if toolbox is not None else {},
        conversation=conversation,
        started=time.perf_counter(),
        page_tools=page_tools if page_tools is not None else {},
        client_tools=client_tools if client_tools is not None else {},
    )


def runtime(ctx: LeoContext, sink: list[AgentEvent] | None = None) -> Runtime[LeoContext]:
    """`Runtime` с писателем, складывающим события в список."""
    collected = sink if sink is not None else []
    return Runtime(context=ctx, stream_writer=collected.append)


def texts(events: list[AgentEvent], kind: str) -> list[str]:
    """Тексты событий одного вида."""
    return [e.payload["text"] for e in events if e.kind == kind]


@pytest.fixture
async def conversation(session: AsyncSession) -> Conversation:
    """Пустой диалог гостя."""
    row = Conversation(anonymous_id="guest-graph", locale=Locale.RU)
    session.add(row)
    await session.commit()
    await session.refresh(row, ["messages"])
    return row
