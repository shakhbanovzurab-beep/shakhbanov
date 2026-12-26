"""Узел `respond`: ответ читателю.

Единственное место, где собирается итог. Порядок блоков фиксирован: сначала
следы инструментов — они объясняют, на чём основан ответ, — затем сам ответ,
затем источники.
"""

import time
from typing import Any, Final

from langgraph.runtime import Runtime

from app.features.leo.blocks import Block, CiteBlock, TextBlock, ToolBlock
from app.features.leo.composer import compose
from app.features.leo.graph import events, limits
from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.events import AgentOutcome
from app.features.leo.graph.nodes.verify import WRONG_LANGUAGE_FALLBACK
from app.features.leo.graph.state import LeoState
from app.features.leo.i18n import Phrase
from app.features.leo.language import fits, fits_line, shown
from app.features.leo.links import own_links
from app.features.leo.schemas import Citation, TraceStep
from app.shared.enums import Locale

# Действия, о которых есть смысл отчитаться: они меняют работу читателя или
# дают результат. Осмотры в отчёт не идут — читателю важно, что сделано, а не
# что просмотрено.
LAB_WORK: Final[frozenset[str]] = frozenset(
    {
        "write_code",
        "edit_cell_range",
        "append_cell",
        "insert_cell",
        "run_block",
        "run_all",
        "check_exercise",
    },
)

# Сколько последних действий пересказывать: отчёт — это напоминание, а не
# протокол, и читать его длиннее ответа читателю незачем.
MAX_REPORTED: Final = 6


def dedupe(citations: list[Citation]) -> list[Citation]:
    """Убирает повторные ссылки, сохраняя порядок первого упоминания."""
    seen: set[str] = set()
    unique: list[Citation] = []
    for citation in citations:
        if citation.slug not in seen:
            seen.add(citation.slug)
            unique.append(citation)
    return unique


def to_blocks(
    answer: str,
    trace: list[TraceStep],
    citations: list[Citation],
    locale: Locale,
) -> list[Block]:
    """Складывает ответ в блоки контракта.

    Ответ модели приходит одним markdown-текстом; `compose` разбирает его на
    код, формулы, таблицы, диаграммы и цитаты. Если распознать нечего,
    остаётся один текстовый блок — как было до разбора.
    """
    blocks: list[Block] = [
        ToolBlock(
            tool=step.tool or "unknown",
            note=step.label,
            status="error" if step.is_error else "ok",
        )
        for step in trace
    ]
    if answer:
        blocks.extend(compose(answer, locale) or [TextBlock(role="assistant", text=answer)])
    blocks.extend(CiteBlock(slug=c.slug, title=c.title, meta=c.meta) for c in citations)
    return blocks


STOPPED = Phrase(
    "\n\nОстановился, не закончив: {reason}. Ходов — {steps}, запусков кода — {runs}.",
    "\n\nI stopped before finishing: {reason}. Moves: {steps}, code runs: {runs}.",
)
PROGRESS = Phrase(
    " Сделано шагов плана: {done} из {total}.", " Plan steps done: {done} of {total}."
)
GUESS = Phrase(" Непроверенная гипотеза: {guess}", " Unverified hypothesis: {guess}")
DONE_IN_LAB = Phrase("Успел сделать вот что:", "Here is what I managed to do:")


def stopped_note(state: LeoState, locale: Locale) -> str:
    """Приписка о том, что ход оборвался по пределу.

    Молча оборвавшийся агент выглядит как решивший задачу. Читателю говорится
    и причина, и что успело произойти: сколько ходов сделано, сколько раз код
    запускался. По этому видно, стоит ли переспрашивать.

    Непроверенная гипотеза называется здесь же. §7 требует этого прямо:
    остановившись, не починив, агент обязан сказать, на чём остановился, —
    иначе читателю придётся начинать разбор с нуля.
    """
    if state.stop_reason is None:
        return ""
    done = sum(1 for step in state.plan if step.status == "done")
    progress = PROGRESS(locale, done=done, total=len(state.plan)) if state.plan else ""
    # Гипотезу пишет модель; на чужом языке она читателю не показывается.
    shown = state.hypothesis and fits_line(state.hypothesis, locale)
    guess = GUESS(locale, guess=state.hypothesis) if shown else ""
    reason = limits.explain(state.stop_reason, locale)
    return STOPPED(locale, reason=reason, steps=state.steps, runs=state.runs) + progress + guess


def done_in_lab(state: LeoState, locale: Locale) -> str:
    """Что агент успел сделать в лаборатории, словами.

    Нужно там, где ход оборвался, не дойдя до ответа. Общая заглушка про
    материалы блога в этом случае и неверна, и обидна: агент писал код и
    запускал его, а читателю сообщают, что в блоге ничего не нашлось. Пусть
    вместо неё будет отчёт о сделанном — по нему видно, с чего продолжать.
    """
    done = [item for item in state.actions if item.ok and item.action in LAB_WORK]
    if not done:
        return ""
    # Отметку пишет интерфейс; на чужом языке вместо неё — имя действия.
    lines = "\n".join(
        f"— {item.note if item.note and shown(item.note, locale) else item.action}"
        for item in done[-MAX_REPORTED:]
    )
    return f"{DONE_IN_LAB(locale)}\n{lines}"


async def own_answer(state: LeoState, context: LeoContext) -> str:
    """Ответ модели, приведённый к версии читателя.

    Ссылки сверяются с каталогом и ведут только в версию читателя. Ответ не
    на его языке сюда доходит, только если ход оборвался раньше, чем `verify`
    успел вернуть модель переписать, — и тогда читатель получает отказ, а не
    текст на чужом языке.
    """
    if not state.answer:
        return ""
    if not fits(state.answer, context.locale):
        return context.say(WRONG_LANGUAGE_FALLBACK)
    async with context.tool_session() as session:
        return await own_links(session, state.answer, context.locale)


async def respond(state: LeoState, runtime: Runtime[LeoContext]) -> dict[str, Any]:
    """Собирает итог обращения и отдаёт его последним событием потока."""
    context = runtime.context
    locale = context.locale
    said = await own_answer(state, context)
    answer = (said or done_in_lab(state, locale) or context.fallback_answer) + stopped_note(
        state,
        locale,
    )
    citations = dedupe(state.citations)

    runtime.stream_writer(
        events.finished(
            AgentOutcome(
                answer=answer,
                blocks=to_blocks(answer, state.trace, citations, locale),
                citations=citations,
                trace=state.trace,
                actions=state.actions,
                stop_reason=state.stop_reason,
                prompt_tokens=state.prompt_tokens,
                completion_tokens=state.completion_tokens,
                cost_usd=round(state.cost_usd, 6),
                model=state.model,
                latency_ms=int((time.perf_counter() - context.started) * 1000),
            ),
        ),
    )
    return {"answer": answer, "citations": citations}
