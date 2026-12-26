"""Прогон графа под один вопрос читателя.

Здесь решается три вопроса: начинать ход заново или продолжить прерванный, с
каким потолком шагов пускать граф и как показать наружу остановку на команде
интерфейсу. Всё остальное — работа узлов.

Команда доезжает прерыванием, а не событием узла. Причина в устройстве
возобновления: LangGraph выполняет тело прерванного узла заново, и всё, что
узел успел написать в поток, ушло бы читателю второй раз. Прерывание
показывается ровно один раз на остановку.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, Durability

from app.core.config import settings
from app.core.logging import get_logger
from app.features.leo.commands import CommandOutcome, CommandRequest
from app.features.leo.graph import events
from app.features.leo.graph.builder import Checkpointer, LeoGraph, build
from app.features.leo.graph.checkpoint import thread_id
from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.events import AgentEvent
from app.features.leo.graph.state import LeoState, fresh
from app.features.leo.models import Conversation
from app.features.leo.page import PageContext

log = get_logger(__name__)

_compiled: LeoGraph | None = None
_compiled_with: Checkpointer | None = None


def compiled(checkpointer: Checkpointer | None) -> LeoGraph:
    """Скомпилированный граф под этот чекпоинтер.

    Сборка кэшируется: у приложения чекпоинтер один на процесс, и собирать
    граф заново на каждый вопрос незачем. Тест приносит свой — тогда граф
    пересобирается, и состояние одного теста не протекает в другой.
    """
    global _compiled, _compiled_with  # noqa: PLW0603 — один собранный граф на процесс
    if _compiled is None or _compiled_with is not checkpointer:
        _compiled = build(checkpointer)
        _compiled_with = checkpointer
    return _compiled


def step_limit() -> int:
    """Потолок шагов графа.

    Это предохранитель, а не рабочее ограничение: работу останавливает узел
    `act` по числу ходов модели. Одна итерация стоит до трёх шагов графа
    (`reason`, `act`, `execute`), команда интерфейсу — ещё по два на каждую
    (`delegate`, `act`), плюс `observe` и `respond` по краям. Запас взят так,
    чтобы предохранитель не срабатывал раньше настоящего предела: читателю
    нужен ответ, а не обрыв.
    """
    return 4 * settings.leo_max_tool_iterations + 12


def config_of(conversation: Conversation) -> RunnableConfig:
    """Конфигурация прогона: поток диалога и потолок шагов."""
    return {
        "configurable": {"thread_id": thread_id(conversation)},
        "recursion_limit": step_limit(),
    }


async def resumable(graph: LeoGraph, config: RunnableConfig, question: str) -> bool:
    """Есть ли на этом потоке недоделанный ход по тому же вопросу.

    Сверка по вопросу обязательна. Прерванный ход возобновляется только тогда,
    когда читатель спрашивает то же самое: новый вопрос — это новый ход, и
    доигрывать под него чужой план нельзя.
    """
    if graph.checkpointer is None:
        return False
    snapshot = await graph.aget_state(config)
    return bool(snapshot.next) and snapshot.values.get("question") == question


@dataclass(frozen=True, slots=True)
class Suspended:
    """Остановленный ход: чего он ждёт и на какой вопрос отвечал."""

    command: CommandRequest
    question: str


async def suspended(
    conversation: Conversation,
    checkpointer: Checkpointer | None,
) -> Suspended | None:
    """Ход, стоящий на команде; `None` — поток ничего не ждёт.

    По нему сверяется квитанция: продолжить можно только ту команду, которая
    действительно была задана. Вопрос берётся оттуда же — он понадобится,
    чтобы сохранить реплику, когда ход наконец дойдёт до ответа.
    """
    graph = compiled(checkpointer)
    if graph.checkpointer is None:
        return None
    snapshot = await graph.aget_state(config_of(conversation))
    for stop in snapshot.interrupts:
        return Suspended(
            command=CommandRequest.model_validate(stop.value),
            question=str(snapshot.values.get("question", "")),
        )
    return None


async def snapshot(
    conversation: Conversation,
    checkpointer: Checkpointer | None,
) -> LeoState | None:
    """Состояние потока таким, каким его застали; `None` — потока нет.

    Нужно отмене: ход оборвался посреди работы, и всё, что агент успел сделать
    в интерфейсе читателя, лежит здесь. Не записать это в журнал значило бы
    потерять след действий, которые в блокноте уже произошли.
    """
    graph = compiled(checkpointer)
    if graph.checkpointer is None:
        return None
    values = (await graph.aget_state(config_of(conversation))).values
    return LeoState.model_validate(values) if values else None


async def discard(
    conversation: Conversation,
    checkpointer: Checkpointer | None,
) -> None:
    """Снимает состояние потока: следующий вопрос начинается с чистого листа.

    Диалог от этого не теряется — реплики лежат в базе, и `observe` собирает
    историю оттуда. Снимается ровно недоделанный ход: оставить его значило бы
    хранить прерывание, которого читатель уже не ждёт, и однажды доиграть
    команду, отменённую полчаса назад.
    """
    if checkpointer is None:
        return
    await checkpointer.adelete_thread(thread_id(conversation))


async def _stream(
    graph: LeoGraph,
    config: RunnableConfig,
    payload: Any,
    context: LeoContext,
) -> AsyncIterator[AgentEvent]:
    """Гоняет граф и переводит его вывод в события агента."""
    # Чекпоинт пишется до перехода к следующему шагу. Иначе перезапуск API
    # посреди хода терял бы последний шаг, и возобновление начинало бы его
    # заново — с повторным вызовом инструментов.
    #
    # Без чекпоинтера значение не просто бесполезно, а разрушительно: граф
    # ждёт обещание записи, которого никто не создавал, и падает на
    # AttributeError вместо ответа.
    durability: Durability | None = "sync" if graph.checkpointer is not None else None

    async for mode, chunk in graph.astream(
        payload,
        config,
        context=context,
        stream_mode=["custom", "updates"],
        durability=durability,
    ):
        if mode == "custom" and isinstance(chunk, AgentEvent):
            yield chunk
        elif mode == "updates" and isinstance(chunk, dict):
            for stop in chunk.get("__interrupt__", ()):
                yield events.command(dict(stop.value))


async def run(
    conversation: Conversation,
    question: str,
    context: LeoContext,
    checkpointer: Checkpointer | None,
    page: PageContext | None = None,
) -> AsyncIterator[AgentEvent]:
    """Ведёт один вопрос через граф, отдавая события по мере работы."""
    graph = compiled(checkpointer)
    config = config_of(conversation)

    resuming = await resumable(graph, config, question)
    if resuming:
        log.info("leo_graph_resumed", conversation=str(conversation.id))

    payload = None if resuming else fresh(question, page)
    async for event in _stream(graph, config, payload, context):
        yield event


async def resume(
    conversation: Conversation,
    outcome: CommandOutcome,
    context: LeoContext,
    checkpointer: Checkpointer | None,
) -> AsyncIterator[AgentEvent]:
    """Продолжает ход, получив квитанцию о выполненной команде."""
    graph = compiled(checkpointer)
    async for event in _stream(
        graph,
        config_of(conversation),
        Command(resume=outcome.model_dump(mode="json")),
        context,
    ):
        yield event
