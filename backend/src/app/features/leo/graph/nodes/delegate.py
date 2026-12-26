"""Узел `delegate`: команда интерфейсу и ожидание квитанции.

Здесь граф останавливается. Команда едет полезной нагрузкой прерывания, а не
событием потока: при возобновлении LangGraph выполняет тело узла заново, и
событие, отправленное до `interrupt`, ушло бы читателю второй раз — браузер
исполнил бы команду дважды.

Отсюда же и правило для этого узла: до `interrupt` в нём не должно случаться
ничего необратимого. Выбор команды и её сборка — чистые, их повтор безвреден.

За раз обрабатывается одна команда. Их и не бывает много, а последовательность
здесь важнее скорости: перейти и подсветить блок на новой странице — это два
шага, а не два одновременных действия.
"""

from typing import Any, Literal

from langgraph.runtime import Runtime
from langgraph.types import Command, interrupt
from pydantic import ValidationError

from app.core.logging import get_logger
from app.features.leo.commands import CommandOutcome, CommandRequest
from app.features.leo.graph import events, limits
from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.state import ActionRecord, Attempt, LeoState, ToolRequest
from app.features.leo.i18n import Phrase
from app.features.leo.language import shown
from app.features.leo.page_locale import block_in
from app.features.leo.schemas import TraceStep
from app.features.leo.tools import ToolResult
from app.shared.enums import Locale

log = get_logger(__name__)

# Что записать, если с той стороны пришло не пойми что. Молча считать команду
# выполненной нельзя: агент не вправе сказать «сделал» без квитанции.
BROKEN_NOTE = Phrase("интерфейс не подтвердил выполнение", "the interface did not confirm it")
DONE = Phrase("выполнено", "done")
NOT_DONE = Phrase("не выполнено", "not done")
DONE_HEAD = Phrase("Выполнено: {note}", "Done: {note}")
NOT_DONE_HEAD = Phrase("Не выполнено: {note}", "Not done: {note}")


def _pick(state: LeoState, client: dict[str, Any]) -> tuple[int, ToolRequest] | None:
    """Первый невыполненный вызов, который умеет только браузер."""
    for index, call in enumerate(state.pending):
        if call.name in client:
            return index, call
    return None


def _attempt(call: ToolRequest, *, ok: bool) -> Attempt | None:
    """Попытка решить — если этот вызов ею был.

    Записывается вместе с исходом: по ней `act` не даст повторить то, что уже
    не сработало.
    """
    code = call.arguments.get("code")
    if not isinstance(code, str) or not code.strip():
        return None
    return Attempt(
        code_hash=limits.code_hash(code),
        block_id=str(call.arguments.get("block_id", "")),
        ok=ok,
    )


def _before(state: LeoState, call: ToolRequest) -> str | None:
    """Код блока до правки — из снимка страницы, приехавшего с вопросом."""
    block_id = str(call.arguments.get("block_id", ""))
    block = state.page.block(block_id) if state.page is not None else None
    return block.code if block is not None else None


def _action(
    state: LeoState,
    call: ToolRequest,
    receipt: CommandOutcome,
    *,
    ok: bool,
) -> ActionRecord:
    """Запись в журнал: что сделано, где, что было и что стало.

    «Что стало» знает только та сторона, которая правила: у точечной правки
    результат на сервере не восстановить, строки склеивает клиент. Поэтому он
    и приезжает квитанцией.
    """
    return ActionRecord(
        action=call.name,
        block_id=str(call.arguments.get("block_id", "")) or None,
        ok=ok,
        note=receipt.note,
        before=_before(state, call) if receipt.code is not None else None,
        after=receipt.code,
    )


def _record(
    state: LeoState,
    index: int,
    call: ToolRequest,
    *,
    content: str,
    step: TraceStep,
    receipt: CommandOutcome,
    locale: Locale,
) -> dict[str, Any]:
    """Кладёт исход команды в диалог, в журнал и снимает вызов с очереди.

    Здесь же обновляется снимок страницы. §4.2 требует свежего снимка после
    каждой мутации, и без него агент действовал бы по картине, снятой в начале
    хода, — той самой, которую он только что сам и поменял: дописанной ячейки
    в ней нет, запущенная выглядит невыполненной, а сослаться на собственный
    прошлый шаг нельзя.
    """
    attempt = _attempt(call, ok=not step.is_error)
    page = state.page
    if receipt.block is not None and page is not None:
        # Свежий снимок блока приходит из браузера и приводится к языку
        # читателя так же, как снимок страницы в начале хода.
        page = page.refreshed(block_in(receipt.block, locale))
    return {
        "page": page,
        "messages": [
            *state.messages,
            {"role": "tool", "tool_call_id": call.call_id, "content": content},
        ],
        "trace": [*state.trace, step],
        "pending": [*state.pending[:index], *state.pending[index + 1 :]],
        "attempts": [*state.attempts, attempt] if attempt is not None else state.attempts,
        "actions": [*state.actions, _action(state, call, receipt, ok=not step.is_error)],
    }


Next = Literal["delegate", "execute", "inspect"]


def _onward(rest: list[ToolRequest], runtime: Runtime[LeoContext]) -> Next:
    """Куда идти после исполненной команды.

    Не в `act`: там пустая очередь означает «модель ответила словами», и ход
    ушёл бы в ответ, не показав модели результат команды. Возвращаться нужно
    через разбор — ровно как после серверных инструментов: сначала `inspect`
    смотрит, что вернулось, и только потом слово снова за моделью.

    Строка состояния для следующего шага уходит здесь же, то есть уже после
    прерывания: всё, что написано до него, при возобновлении повторяется.
    """
    context = runtime.context
    for call in rest:
        if call.name in context.client_tools:
            runtime.stream_writer(events.step(context.running_label(call.name)))
            return "delegate"
    if rest:
        for call in rest:
            runtime.stream_writer(events.step(context.running_label(call.name)))
        return "execute"
    return "inspect"


async def delegate(state: LeoState, runtime: Runtime[LeoContext]) -> Command[Next]:
    """Просит интерфейс выполнить команду и дожидается ответа."""
    client = runtime.context.client_tools
    chosen = _pick(state, client)
    if chosen is None:
        # Узел позвали зря: команд не осталось. Состояние не трогаем.
        return Command(goto="inspect")

    index, call = chosen
    context = runtime.context
    tool = client[call.name]
    arguments: dict[str, Any] | ToolResult = call.arguments
    if tool.vets_catalogue:
        # Слаг и маршрут, названные моделью, сверяются с каталогом до команды.
        # Чтение без побочных действий: при возобновлении узел выполнится
        # заново, и повтор сверки безвреден.
        async with context.tool_session() as session:
            arguments = await tool.vet(session, call.arguments)
    built = arguments if isinstance(arguments, ToolResult) else tool.build(state.page, arguments)

    if isinstance(built, ToolResult):
        # Отказ, для которого браузер не нужен: блока нет, маршрут чужой.
        update = _record(
            state,
            index,
            call,
            content=built.content,
            step=TraceStep(label=built.summary, tool=call.name, is_error=True),
            receipt=CommandOutcome(ok=False, note=built.summary),
            locale=context.locale,
        )
        return Command(update=update, goto=_onward(update["pending"], runtime))

    request = CommandRequest(call_id=call.call_id, command=built)
    try:
        receipt = CommandOutcome.model_validate(interrupt(request.model_dump(mode="json")))
    except ValidationError:
        log.warning("leo_command_receipt_invalid", tool=call.name)
        receipt = CommandOutcome(ok=False, note=context.say(BROKEN_NOTE))

    # Отметку пишет интерфейс, и она уходит читателю строкой шага. Модель
    # получает её как есть — в ней текст ошибки, по которому чинят, — а
    # читатель видит её, только если она на его языке.
    fallback = context.say(DONE if receipt.ok else NOT_DONE)
    told = receipt.note or fallback
    note = told if shown(told, context.locale) else fallback
    update = _record(
        state,
        index,
        call,
        content=context.say(DONE_HEAD if receipt.ok else NOT_DONE_HEAD, note=told),
        # Подпись — только суть: название действия читатель уже видит рядом,
        # и «ask_user: читатель выбрал…» повторяло его именем функции.
        step=TraceStep(label=note, tool=call.name, is_error=not receipt.ok),
        receipt=receipt,
        locale=context.locale,
    )
    return Command(update=update, goto=_onward(update["pending"], runtime))
