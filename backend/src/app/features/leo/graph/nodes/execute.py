"""Узел `execute`: исполнение инструментов одного хода.

Инструменты одного хода независимы, поэтому идут одновременно: поиск по блогу
и подбор рекомендаций ждут ответа базы, и ждать их по очереди значит складывать
задержки на пустом месте. Результаты возвращаются в порядке запроса, а не в
порядке готовности — иначе трассировка меняла бы вид от прогона к прогону.
"""

import asyncio
import time
from typing import Any

from langgraph.runtime import Runtime

from app.core.logging import get_logger
from app.features.leo.graph import events
from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.state import LeoState, ToolRequest
from app.features.leo.i18n import Phrase
from app.features.leo.page import PageContext
from app.features.leo.schemas import Citation, TraceStep

log = get_logger(__name__)

# Сколько текста инструмента доезжает до модели. Дальше — обрезка: длинный
# вывод вытесняет из окна и вопрос, и историю.
TOOL_RESULT_LIMIT = 8_000

ToolOutcome = tuple[str, TraceStep, list[Citation]]

UNAVAILABLE = Phrase("Инструмент {tool} недоступен.", "Tool {tool} is unavailable.")
UNKNOWN = Phrase("Неизвестный инструмент {tool}", "Unknown tool {tool}")
SILENT = Phrase(
    "Инструмент {tool} не ответил за {seconds} с.",
    "Tool {tool} did not answer within {seconds} s.",
)
SILENT_STEP = Phrase("{tool}: не дождался ответа", "{tool}: no answer in time")
FAILED = Phrase("Инструмент {tool} завершился ошибкой.", "Tool {tool} failed.")
FAILED_STEP = Phrase("Ошибка в {tool}", "Error in {tool}")


async def run_tool(
    context: LeoContext,
    call: ToolRequest,
    page: PageContext | None = None,
) -> ToolOutcome:
    """Исполняет один вызов инструмента и замеряет его длительность.

    Сбой инструмента не рвёт диалог: он возвращается моделью прочитанным
    текстом и отдельным шагом трассы с пометкой об ошибке.
    """
    started = time.perf_counter()

    # Инструмент страницы отвечает по снимку, приехавшему с вопросом: базы ему
    # не нужно, и сессию под него открывать незачем.
    reader = context.page_tools.get(call.name)
    if reader is not None:
        outcome = reader.read(page, call.arguments)
        return (
            outcome.content[:TOOL_RESULT_LIMIT],
            TraceStep(label=outcome.summary, tool=call.name, duration_ms=_elapsed(started)),
            [Citation(**citation) for citation in outcome.citations],
        )

    tool = context.toolbox.get(call.name)
    if tool is None:
        return (
            context.say(UNAVAILABLE, tool=call.name),
            TraceStep(
                label=context.say(UNKNOWN, tool=call.name),
                tool=call.name,
                duration_ms=_elapsed(started),
                is_error=True,
            ),
            [],
        )

    try:
        # У каждого инструмента свой потолок (§5). Зависший вызов — база не
        # ответила, поиск ушёл в никуда — не должен держать весь ход: у хода
        # свой бюджет времени, и упереться в него из-за одного вызова значит
        # потерять всё, что агент успел сделать.
        async with asyncio.timeout(tool.timeout_seconds), context.tool_session() as session:
            result = await tool.run(session, call.arguments)
    except TimeoutError:
        log.warning("leo_tool_timeout", tool=call.name, seconds=tool.timeout_seconds)
        return (
            context.say(SILENT, tool=call.name, seconds=f"{tool.timeout_seconds:.0f}"),
            TraceStep(
                label=context.say(SILENT_STEP, tool=call.name),
                tool=call.name,
                duration_ms=_elapsed(started),
                is_error=True,
            ),
            [],
        )
    except Exception as exc:  # noqa: BLE001 — сбой инструмента не должен рвать диалог
        log.warning("leo_tool_failed", tool=call.name, error=str(exc))
        return (
            context.say(FAILED, tool=call.name),
            TraceStep(
                label=context.say(FAILED_STEP, tool=call.name),
                tool=call.name,
                duration_ms=_elapsed(started),
                is_error=True,
            ),
            [],
        )

    return (
        result.content[:TOOL_RESULT_LIMIT],
        TraceStep(label=result.summary, tool=call.name, duration_ms=_elapsed(started)),
        [Citation(**citation) for citation in result.citations],
    )


async def execute(state: LeoState, runtime: Runtime[LeoContext]) -> dict[str, Any]:
    """Исполняет запрошенные инструменты и возвращает их модели."""
    context = runtime.context
    results = await asyncio.gather(
        *(run_tool(context, call, state.page) for call in state.pending),
    )

    messages = list(state.messages)
    trace = list(state.trace)
    citations = list(state.citations)
    for call, (content, step, found) in zip(state.pending, results, strict=True):
        trace.append(step)
        citations.extend(found)
        messages.append({"role": "tool", "tool_call_id": call.call_id, "content": content})
        runtime.stream_writer(events.step(step.label))

    return {"messages": messages, "trace": trace, "citations": citations, "pending": []}


def _elapsed(started: float) -> int:
    """Миллисекунды с начала вызова."""
    return int((time.perf_counter() - started) * 1000)
