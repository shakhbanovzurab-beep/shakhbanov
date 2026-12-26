"""Ядро песочницы: сессия, ошибки и поток вывода."""

import time

from app.features.lab.outputs import ErrorOutput, ValueOutput
from app.features.lab.sandbox.agent import Agent
from app.features.lab.sandbox.orders import RunOrder
from tests.lab_sandbox.sandbox_runs import only, printed, run


async def test_cell_prints(kernel: Agent) -> None:
    result = await run(kernel, "print('привет')")

    assert result.status == "success"
    assert printed(result) == "привет\n"


async def test_variables_survive_between_cells(kernel: Agent) -> None:
    """Ноутбук делит ядро: вторая ячейка видит заведённое первой."""
    await run(kernel, "orders = [3, 1, 2]")
    result = await run(kernel, "sorted(orders)")

    assert only(result, ValueOutput).text == "[1, 2, 3]"


async def test_single_run_starts_from_nothing(kernel: Agent) -> None:
    """Одиночному заданию состояние не продолжают."""
    await run(kernel, "secret = 1")
    result = await run(kernel, "secret", keep_state=False)

    assert only(result, ErrorOutput).ename == "NameError"


async def test_execution_count_grows(kernel: Agent) -> None:
    first = await run(kernel, "1")
    second = await run(kernel, "2")

    assert (first.execution_count, second.execution_count) == (1, 2)


async def test_last_expression_becomes_a_value(kernel: Agent) -> None:
    result = await run(kernel, "a = 6\nb = 7\na * b")

    assert only(result, ValueOutput).text == "42"


async def test_error_keeps_the_real_name(kernel: Agent) -> None:
    result = await run(kernel, "1 / 0")

    error = only(result, ErrorOutput)
    assert (error.ename, error.evalue) == ("ZeroDivisionError", "division by zero")


async def test_traceback_shows_the_line(kernel: Agent) -> None:
    result = await run(kernel, "x = 1\ny = 2\nнет_такой")

    assert only(result, ErrorOutput).traceback == ["  строка 3: нет_такой"]


async def test_error_does_not_kill_the_kernel(kernel: Agent) -> None:
    await run(kernel, "value = 5")
    await run(kernel, "1 / 0")

    assert (await run(kernel, "value")).status == "success"


# --- Поток ---------------------------------------------------------------


async def test_output_arrives_while_the_cell_runs(kernel: Agent) -> None:
    """Печать перед долгим счётом появляется сразу, а не в конце."""
    await run(kernel, "1")

    started = time.monotonic()
    first_at: float | None = None
    async for chunk in kernel.execute(
        RunOrder(
            code="import time\nprint('считаю')\ntime.sleep(1.5)\nprint('готово')",
            keep_state=True,
            timeout_ms=15_000,
        ),
    ):
        if first_at is None and getattr(chunk, "output", None) is not None:
            first_at = time.monotonic() - started

    assert first_at is not None
    assert first_at < 1.0, "первая строка дождалась конца ячейки"
