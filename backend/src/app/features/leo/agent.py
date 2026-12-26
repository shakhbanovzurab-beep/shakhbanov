"""Агент Leo: вопрос → инструменты → ответ с источниками.

Работу ведёт граф (`app.features.leo.graph`), здесь остался фасад. Он собирает
зависимости узлов, отдаёт события наружу и складывает ход в базу — то есть
ровно то, что нужно роутеру и сервису, и ничего из устройства цикла.

Прежний ручной `for` по числу итераций жил здесь же. Его не стало: цикл теперь
описан рёбрами графа, а состояние переживает обрыв связи и перезапуск API.
"""

import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.core.logging import get_logger
from app.core.metrics import observe_leo_tool, observe_leo_turn, observe_llm
from app.features.leo.blog_tools import build_toolbox
from app.features.leo.commands import CommandOutcome
from app.features.leo.content import build_content_tools
from app.features.leo.data_tools import build_data_tools
from app.features.leo.dialogue import build_dialogue_tools, build_report_tools
from app.features.leo.graph.builder import Checkpointer
from app.features.leo.graph.checkpoint import checkpointer
from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.events import AgentEvent, AgentOutcome
from app.features.leo.graph.nodes.observe import system_prompt
from app.features.leo.graph.nodes.respond import dedupe, stopped_note, to_blocks
from app.features.leo.graph.runner import Suspended, discard, resume, run, snapshot, suspended
from app.features.leo.hands import build_hand_tools
from app.features.leo.i18n import Phrase
from app.features.leo.inspection import build_inspection_tools
from app.features.leo.language import fits
from app.features.leo.llm import LLMUnavailableError, OpenRouterClient
from app.features.leo.models import AgentAction, Conversation, Message, ToolCall
from app.features.leo.navigation import build_client_tools
from app.features.leo.page import PageContext
from app.features.leo.page_locale import page_in
from app.features.leo.perception import build_page_tools
from app.features.leo.tools import ClientTool, PageTool, Tool
from app.shared.enums import Locale

log = get_logger(__name__)

__all__ = ["AgentEvent", "AgentOutcome", "LeoAgent", "cancelled", "persist_turn"]

STOPPED_ON_REQUEST = Phrase("Остановился по вашей просьбе.", "Stopped at your request.")


class LeoAgent:
    """Ведёт диалог: собирает контекст обращения и прогоняет его через граф."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        llm: OpenRouterClient | None = None,
        locale: Locale = Locale.RU,
        user_id: UUID | None = None,
        sessions: async_sessionmaker[AsyncSession] | None = None,
        interactive: bool = False,
    ) -> None:
        self._session = session
        self._llm = llm or OpenRouterClient()
        self._locale = locale
        self._user_id = user_id
        self._toolbox: dict[str, Tool] = {
            **build_toolbox(locale, user_id),
            **build_data_tools(locale),
            **build_content_tools(locale),
            **build_report_tools(locale),
        }
        self._page_tools: dict[str, PageTool] = build_page_tools(locale)
        # Команды браузеру предлагаются только тому, кто способен их выполнить.
        # Обычный POST /leo/messages ответа от интерфейса не ждёт, и предложить
        # там «перейти» значило бы пообещать действие, которого не будет.
        self._client_tools: dict[str, ClientTool] = (
            {
                **build_client_tools(locale),
                **build_hand_tools(locale),
                **build_inspection_tools(locale),
                **build_dialogue_tools(locale),
            }
            if interactive
            else {}
        )
        self._sessions = sessions

    async def system_prompt(self) -> str:
        """Активный промпт из админки, иначе — значение по умолчанию."""
        return await system_prompt(self._session, self._locale)

    async def awaiting(self, conversation: Conversation) -> Suspended | None:
        """Ход, остановленный на команде интерфейсу."""
        return await suspended(conversation, checkpointer())

    def _context(self, conversation: Conversation) -> LeoContext:
        """Зависимости узлов под это обращение.

        Собирается на каждый вопрос, а не на агента: секундомер обращения
        обязан начинаться здесь, иначе длительность второго вопроса считалась
        бы от первого.
        """
        return LeoContext(
            session=self._session,
            llm=self._llm,
            locale=self._locale,
            toolbox=self._toolbox,
            conversation=conversation,
            started=time.perf_counter(),
            page_tools=self._page_tools,
            client_tools=self._client_tools,
            sessions=self._sessions,
        )

    async def stream(
        self,
        conversation: Conversation,
        question: str,
        page: PageContext | None = None,
    ) -> AsyncIterator[AgentEvent]:
        """Ведёт диалог, отдавая текст по мере генерации.

        Куски текста уходят сразу — читатель видит ответ с первых токенов, а
        не после того, как модель договорит. Шаги инструментов идут между
        ходами и объясняют паузу. Последним событием приходит итог.
        """
        # Снимок страницы — слова браузера; в состояние графа он попадает уже
        # приведённым к версии читателя: заголовок статьи из каталога, без
        # текста чужой языковой версии.
        own = await page_in(self._session, page, self._locale)
        async for event in run(
            conversation,
            question,
            self._context(conversation),
            checkpointer(),
            own,
        ):
            yield event

    async def continue_after(
        self,
        conversation: Conversation,
        outcome: CommandOutcome,
    ) -> AsyncIterator[AgentEvent]:
        """Продолжает ход, получив квитанцию о выполненной команде."""
        async for event in resume(
            conversation,
            outcome,
            self._context(conversation),
            checkpointer(),
        ):
            yield event

    async def cancel(self, conversation: Conversation) -> tuple[str, AgentOutcome] | None:
        """Останавливает начатый ход и собирает из него итог."""
        return await cancelled(conversation, checkpointer())

    async def answer(self, conversation: Conversation, question: str) -> AgentOutcome:
        """Полный цикл без потока: нужен обычному POST /leo/messages.

        Реализован поверх `stream`, чтобы у обоих эндпоинтов был один цикл
        работы агента и они не расходились в поведении.
        """
        async for event in self.stream(conversation, question):
            if event.outcome is not None:
                return event.outcome
        raise LLMUnavailableError("Агент не собрал ответ")


async def cancelled(
    conversation: Conversation,
    checkpointer: Checkpointer | None,
) -> tuple[str, AgentOutcome] | None:
    """Останавливает начатый ход и собирает из него итог.

    Отмена — законный исход, а не сбой: читатель вправе передумать. Но всё,
    что агент успел сделать в его блокноте, уже произошло, и в журнал это
    обязано попасть — иначе в аудите останется дыра ровно там, где
    читатель прервал работу.

    Поток снимается: следующий вопрос начинается заново. Прерывание,
    которого читатель уже не ждёт, хранить незачем — иначе однажды
    доиграется команда, отменённая полчаса назад.
    """
    started = time.perf_counter()
    state = await snapshot(conversation, checkpointer)
    await discard(conversation, checkpointer)
    if state is None or not state.question:
        return None

    # Вопрос берётся из состояния: только оно знает, на что этот ход
    # отвечал. Реплика без вопроса в диалоге выглядела бы ответом ниоткуда.
    # Язык — диалога: отмена приходит без страницы, а диалог помнит, в
    # какой версии сайта его начали.
    locale = conversation.locale
    stopped = state.model_copy(update={"stop_reason": "cancelled"})
    said = state.answer if state.answer and fits(state.answer, locale) else ""
    answer = (said or STOPPED_ON_REQUEST(locale)) + stopped_note(stopped, locale)
    citations = dedupe(state.citations)
    return state.question, AgentOutcome(
        answer=answer,
        blocks=to_blocks(answer, state.trace, citations, locale),
        citations=citations,
        trace=state.trace,
        actions=state.actions,
        stop_reason="cancelled",
        prompt_tokens=state.prompt_tokens,
        completion_tokens=state.completion_tokens,
        cost_usd=round(state.cost_usd, 6),
        model=state.model,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )


def persist_turn(
    conversation: Conversation,
    question: str,
    outcome: AgentOutcome,
) -> tuple[Message, Message]:
    """Складывает вопрос и ответ в диалог вместе с трассировкой и расходом."""
    now = datetime.now(UTC)
    user_message = Message(conversation_id=conversation.id, role="user", content=question)
    assistant_message = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=outcome.answer,
        blocks=[block.model_dump() for block in outcome.blocks],
        citations=[c.model_dump() for c in outcome.citations],
        prompt_tokens=outcome.prompt_tokens,
        completion_tokens=outcome.completion_tokens,
        cost_usd=outcome.cost_usd,
        latency_ms=outcome.latency_ms,
        model=outcome.model,
    )
    # Журнал действий: что агент поменял в интерфейсе, что было и что стало.
    # Пишется вместе с репликой, а не по ходу дела: коммитить ход наполовину
    # нельзя, а до ответа он может и не дойти — тогда всё лежит в чекпоинте.
    assistant_message.actions = [
        AgentAction(
            created_at=now,
            conversation_id=conversation.id,
            action=action.action,
            block_id=action.block_id,
            ok=action.ok,
            note=action.note or None,
            before=action.before,
            after=action.after,
            step_index=index,
        )
        for index, action in enumerate(outcome.actions)
    ]
    assistant_message.tool_calls = [
        ToolCall(
            created_at=now,
            tool_name=step.tool or "unknown",
            result_summary=step.label,
            duration_ms=step.duration_ms,
            is_error=step.is_error,
            step_index=index,
        )
        for index, step in enumerate(outcome.trace)
    ]
    conversation.total_tokens += outcome.prompt_tokens + outcome.completion_tokens
    conversation.total_cost_usd += outcome.cost_usd
    # Расход — метрика, а не только столбец в базе. Стоимость модели видна была
    # лишь тому, кто открыл админку; тревоге по бюджету смотреть было некуда.
    observe_llm(
        outcome.model or settings.leo_model,
        outcome.prompt_tokens,
        outcome.completion_tokens,
        outcome.cost_usd,
    )
    for step in outcome.trace:
        observe_leo_tool(step.tool or "unknown", ok=not step.is_error)
    observe_leo_turn(
        stop_reason=outcome.stop_reason,
        steps=len(outcome.trace),
        debug_rounds=sum(1 for step in outcome.trace if step.is_error),
        cost_usd=outcome.cost_usd,
    )
    if conversation.title is None:
        conversation.title = question[:120]
    return user_message, assistant_message
