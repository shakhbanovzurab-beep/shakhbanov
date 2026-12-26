"""Контракт сообщений Leo: одновременный запуск инструментов."""

import asyncio
import time
from typing import ClassVar

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.features.leo.agent import LeoAgent
from app.features.leo.completion import Completion, ToolInvocation
from app.features.leo.i18n import Phrase
from app.features.leo.models import Conversation
from app.features.leo.tools import Tool, ToolResult
from app.models import User
from app.shared.enums import Locale
from tests.conftest import make_post
from tests.leo_fakes import ScriptedLLM, answer, wants


async def test_tools_of_one_turn_run_concurrently(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Инструменты одного хода независимы — ждать их по очереди незачем."""
    delay = 0.15
    running = 0
    peak = 0

    class SlowTool(Tool):
        """Инструмент, который просто ждёт: важно только наложение по времени."""

        name = "slow"
        running_label = Phrase("Жду…", "Waiting…")
        description = Phrase("Заглушка", "Stub")
        parameters: ClassVar[dict[str, object]] = {"type": "object", "properties": {}}

        async def run(self, session: AsyncSession, arguments: dict[str, object]) -> ToolResult:
            """Держит вызов открытым и считает, сколько их одновременно."""
            del session, arguments
            nonlocal running, peak
            running += 1
            peak = max(peak, running)
            await asyncio.sleep(delay)
            running -= 1
            return ToolResult("готово", "ожидание", [])

    llm = ScriptedLLM(
        [
            Completion(
                content="",
                tool_calls=[
                    ToolInvocation(call_id="a", name="slow", arguments={}),
                    ToolInvocation(call_id="b", name="slow", arguments={}),
                    ToolInvocation(call_id="c", name="slow", arguments={}),
                ],
            ),
            answer("Готово."),
        ],
    )
    agent = LeoAgent(session, llm=llm, locale=Locale.RU, sessions=_detached_sessions())
    agent._toolbox = {"slow": SlowTool(Locale.RU)}

    started = time.perf_counter()
    outcome = await agent.answer(conversation, "Вопрос")
    elapsed = time.perf_counter() - started

    assert peak == 3, "инструменты пошли по очереди"
    assert elapsed < delay * 3, "суммарное время сложилось, а не наложилось"
    assert len(outcome.trace) == 3


async def test_tools_share_the_session_when_no_factory_is_given(
    session: AsyncSession,
    author: User,
    conversation: Conversation,
) -> None:
    """Без фабрики вызовы идут по очереди: одна сессия параллели не терпит."""
    await make_post(session, author, slug="stl", title_ru="Сезонность")
    llm = ScriptedLLM([wants("search_blog", {"query": "Сезонность"}), answer("Готово.")])

    outcome = await LeoAgent(session, llm=llm, locale=Locale.RU).answer(conversation, "Вопрос")

    assert [c.slug for c in outcome.citations] == ["stl"]


def _detached_sessions() -> async_sessionmaker[AsyncSession]:
    """Фабрика сессий без привязки к базе.

    Проверяется наложение вызовов по времени, а не работа с данными: заглушки
    к базе не обращаются, поэтому соединение им не нужно — и транзакция теста
    остаётся нетронутой.
    """
    return async_sessionmaker(expire_on_commit=False)
