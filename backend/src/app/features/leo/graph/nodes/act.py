"""Узел `act`: что делать с тем, о чём попросила модель.

Здесь стоят тормоза, которые обязаны сработать **до** действия: повтор того же
вызова, повтор уже провалившейся попытки и исчерпанный бюджет. Проверять их
после было бы поздно — запуск уже потратил бы процессорные секунды читателя.

Строка «Ищу по блогу» уходит отсюда, до вызова, а не после: она затем и нужна,
чтобы показать, чем занят агент, пока инструмент работает.
"""

import time
from typing import Literal

from langgraph.runtime import Runtime
from langgraph.types import Command

from app.features.leo.graph import events, limits
from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.state import Attempt, LeoState, ToolRequest


def _repeats_a_failure(state: LeoState, calls: list[ToolRequest]) -> bool:
    """Среди вызовов есть попытка, которая уже проваливалась.

    Тот же код в том же блоке даст тот же результат. Второй заход — это не
    упорство, а зацикливание, и §7 требует сменить подход или остановиться.
    """
    for call in calls:
        code = call.arguments.get("code")
        if not isinstance(code, str) or not code.strip():
            continue
        attempt = Attempt(
            code_hash=limits.code_hash(code),
            block_id=str(call.arguments.get("block_id", "")),
            ok=False,
        )
        if limits.already_tried(state, attempt):
            return True
    return False


async def act(
    state: LeoState,
    runtime: Runtime[LeoContext],
) -> Command[Literal["execute", "delegate", "verify"]]:
    """Выбирает: исполнять инструменты, просить интерфейс или отвечать словами."""
    if not state.pending:
        # Модель считает, что готова отвечать. Проверяется, есть ли чем.
        return Command(update={"answering": True}, goto="verify")

    context = runtime.context
    write = runtime.stream_writer
    calls = [limits.signature(call.name, call.arguments) for call in state.pending]

    halt = None
    if limits.repeated_call(state, calls) or _repeats_a_failure(state, state.pending):
        halt = "repeat"
    else:
        halt = limits.exhausted(state, time.perf_counter() - context.started)

    if halt is not None:
        # Ход, на который не осталось права, не начинают: инструменты не зовём.
        return Command(
            update={"pending": [], "last_calls": calls, "stop_reason": halt},
            goto="verify",
        )

    # Команда браузеру идёт первой и по одной. Она останавливает граф до
    # квитанции, и мешать её с серверными вызовами в одном шаге значило бы
    # исполнить их дважды: при возобновлении узел выполняется заново.
    for call in state.pending:
        if call.name in context.client_tools:
            write(events.step(context.running_label(call.name)))
            return Command(update={"last_calls": calls}, goto="delegate")

    for call in state.pending:
        write(events.step(context.running_label(call.name)))
    return Command(update={"last_calls": calls}, goto="execute")
