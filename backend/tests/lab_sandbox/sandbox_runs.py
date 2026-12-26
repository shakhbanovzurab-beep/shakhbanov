"""Разговор с ядром: счёт ячейки и разбор её вывода."""

from app.features.lab.outputs import StreamOutput
from app.features.lab.sandbox.agent import Agent
from app.features.lab.sandbox.orders import RunOrder
from app.features.lab.schemas import ExecutionDone, ExecutionResult


async def run(
    kernel: Agent,
    code: str,
    *,
    keep_state: bool = True,
    timeout_ms: int = 15_000,
    session: str = "default",
) -> ExecutionResult:
    """Считает ячейку и возвращает итог."""
    chunks = [
        chunk
        async for chunk in kernel.execute(
            RunOrder(
                session=session,
                code=code,
                keep_state=keep_state,
                timeout_ms=timeout_ms,
            ),
        )
    ]
    done = chunks[-1]
    assert isinstance(done, ExecutionDone)
    return done.result


def only[T](result: ExecutionResult, kind: type[T]) -> T:
    """Единственный вывод нужного вида."""
    found = [output for output in result.outputs if isinstance(output, kind)]
    assert found, f"нет вывода {kind.__name__}; получено: {result.outputs}"
    return found[0]


def printed(result: ExecutionResult) -> str:
    """Всё, что ячейка напечатала."""
    return "".join(o.text for o in result.outputs if isinstance(o, StreamOutput))
