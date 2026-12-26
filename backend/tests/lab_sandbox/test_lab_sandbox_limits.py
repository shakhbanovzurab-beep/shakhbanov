"""Ядро песочницы: пределы и отмена."""

import asyncio
import resource
import time

import pytest

from app.features.lab.outputs import ErrorOutput, InputOutput, StreamOutput, ValueOutput
from app.features.lab.sandbox.agent import Agent
from app.features.lab.sandbox.orders import RunOrder
from app.features.lab.schemas import ExecutionDone, ExecutionOutputChunk, ExecutionResult
from tests.lab_sandbox.sandbox_runs import only, printed, run


async def test_endless_loop_is_stopped(kernel: Agent) -> None:
    """Цикл останавливается вскоре после таймаута ячейки.

    Ядро поднимается на первой ячейке, и его запуск сюда не относится: замер
    на прогретом ядре. Без прогрева тест мерил импорт научного стека — на
    нагруженной машине 7,5 с при остановке цикла за 0,8 с — и падал на
    исправной песочнице.
    """
    await run(kernel, "pass")
    started = time.monotonic()
    result = await run(kernel, "while True:\n    pass", timeout_ms=800)

    assert result.status == "timeout"
    assert time.monotonic() - started < 5


async def test_session_survives_the_timeout(kernel: Agent) -> None:
    """Прерывание — SIGINT, а не убийство: переменные читателя целы."""
    await run(kernel, "kept = 'на месте'")
    await run(kernel, "while True:\n    pass", timeout_ms=800)

    assert only(await run(kernel, "kept"), ValueOutput).text == "'на месте'"


async def test_output_before_the_timeout_survives(kernel: Agent) -> None:
    result = await run(
        kernel,
        "import time\nprint('дошёл до сюда')\ntime.sleep(30)",
        timeout_ms=900,
    )

    assert result.status == "timeout"
    assert "дошёл до сюда" in printed(result)


async def test_giant_output_is_cut(kernel: Agent) -> None:
    result = await run(kernel, "for i in range(200000):\n    print('строка', i)")

    text = printed(result)
    assert "обрезан" in text
    assert len(text) < 300_000


async def test_memory_hog_hits_the_limit(kernel: Agent) -> None:
    result = await run(kernel, "x = bytearray(2 * 1024 * 1024 * 1024)")

    assert only(result, ErrorOutput).ename == "MemoryError"


async def test_process_limit_is_left_to_the_container(kernel: Agent) -> None:
    """Ядро не занижает предел числа процессов — он считается на пользователя.

    Занизив его, ядро упирается в «can't start new thread» ещё до первой
    ячейки: счётчик выбран соседями по контейнеру. Число процессов ограничивает
    cgroup песочницы, где предел считается правильно.
    """
    result = await run(kernel, "import resource\nresource.getrlimit(resource.RLIMIT_NPROC)")

    assert only(result, ValueOutput).text == str(resource.getrlimit(resource.RLIMIT_NPROC))


async def test_threads_start_inside_a_cell(kernel: Agent) -> None:
    result = await run(
        kernel,
        "import threading\nt = threading.Thread(target=lambda: None)\nt.start(); t.join()\n'ок'",
    )

    assert result.status == "success"


async def test_environment_carries_no_secrets(kernel: Agent) -> None:
    result = await run(kernel, "import os\nsorted(os.environ)")

    text = only(result, ValueOutput).text
    for secret in ("DSN", "PASSWORD", "SECRET", "TOKEN", "KEY", "REDIS", "POSTGRES"):
        assert secret not in text


async def test_input_asks_the_reader_and_waits_for_the_answer(kernel: Agent) -> None:
    """`input` останавливает ячейку и продолжает её ответом читателя."""
    printed: list[str] = []
    result: ExecutionResult | None = None
    prompts: list[str] = []

    async for chunk in kernel.execute(
        RunOrder(code="x = input('число: ')\nint(x) * 2", keep_state=True, timeout_ms=15_000),
    ):
        if isinstance(chunk, ExecutionOutputChunk):
            if isinstance(chunk.output, InputOutput):
                prompts.append(chunk.output.prompt)
                assert await kernel.answer("21")
            elif isinstance(chunk.output, StreamOutput):
                printed.append(chunk.output.text)
        if isinstance(chunk, ExecutionDone):
            result = chunk.result

    assert prompts == ["число: "]
    assert result is not None
    assert result.status == "success"
    assert only(result, ValueOutput).text == "42"
    # Ни просьбы, ни ответа в выводе нет. Эхо терминала здесь лишнее: поле
    # ввода и так показывает набранное, а `a = input()` с `print(a)` печатал
    # бы из-за него один и тот же ответ дважды подряд.
    assert printed == []
    assert not any(isinstance(output, InputOutput) for output in result.outputs)


async def test_answer_without_a_question_is_not_delivered(kernel: Agent) -> None:
    """Ответ в тишину лёг бы в канал заданий и стал бы следующей ячейкой."""
    await run(kernel, "1")

    assert not await kernel.answer("привет")
    assert (await run(kernel, "2 + 2")).status == "success"


# --- Отмена --------------------------------------------------------------


async def test_cancelled_run_stops_the_cell(kernel: Agent) -> None:
    await run(kernel, "1")

    async def forever() -> None:
        async for _ in kernel.execute(
            RunOrder(
                code="import time\nprint('начал')\ntime.sleep(60)",
                keep_state=True,
                timeout_ms=60_000,
            ),
        ):
            pass

    task = asyncio.create_task(forever())
    await asyncio.sleep(1.0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    started = time.monotonic()
    assert (await run(kernel, "1 + 1", timeout_ms=5000)).status == "success"
    assert time.monotonic() - started < 5


async def test_reset_forgets_the_session(kernel: Agent) -> None:
    """«Рестарт» и установка пакетов сбрасывают ядро одинаково."""
    await run(kernel, "kept = 1")
    await kernel.reset()

    assert only(await run(kernel, "kept"), ErrorOutput).ename == "NameError"
