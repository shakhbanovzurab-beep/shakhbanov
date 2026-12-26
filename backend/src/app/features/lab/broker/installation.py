"""Установка пакетов, показанная читателю обычным ходом выполнения."""

import contextlib
import time
from collections.abc import AsyncIterator

import httpx

from app.features.lab.broker.broker import Broker
from app.features.lab.broker.installer import InstallError
from app.features.lab.broker.sandbox import Sandbox
from app.features.lab.outputs import StreamOutput
from app.features.lab.requirements import RequirementError
from app.features.lab.schemas import ExecutionDone, ExecutionResult, ExecutionStarted


async def install_stream(
    hand: "Broker",
    sandbox: Sandbox,
    packages: list[str],
) -> AsyncIterator[bytes]:
    """Установка пакетов, показанная читателю обычным ходом выполнения.

    Ответ той же формы, что и у ячейки: интерфейс не знает, что происходило
    в другом контейнере, и рисует вывод как всегда.
    """
    started = time.perf_counter()

    def chunk(model: ExecutionStarted | ExecutionDone) -> bytes:
        return model.model_dump_json().encode() + b"\n"

    yield chunk(ExecutionStarted(execution_count=None))
    try:
        report = await hand.installer.install(sandbox, packages)
    except (RequirementError, InstallError) as error:
        yield chunk(
            ExecutionDone(
                result=ExecutionResult(
                    status="error",
                    outputs=[
                        StreamOutput(name="stderr", text=f"{error}\n"),
                    ],
                    elapsed_ms=int((time.perf_counter() - started) * 1000),
                ),
            ),
        )
        return

    listed = ", ".join(report.packages)
    text = (
        f"Установлено: {listed}\n"
        f"Занято {report.bytes_written // 2**20} МБ · "
        f"{report.elapsed_ms // 1000} с\n"
        "Ядро перезапущено: импортируйте пакет заново.\n"
    )
    with contextlib.suppress(httpx.HTTPError):
        await hand.client(sandbox).post("/reset", timeout=10)
    yield chunk(
        ExecutionDone(
            result=ExecutionResult(
                status="success",
                outputs=[StreamOutput(name="stdout", text=text)],
                elapsed_ms=int((time.perf_counter() - started) * 1000),
            ),
        ),
    )
