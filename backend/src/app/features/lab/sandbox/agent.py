"""Агент песочницы: один сеанс, один процесс-ядро, один unix-сокет.

Работает внутри контейнера-песочницы. У этого контейнера нет сети, корень
открыт только на чтение, пользователь свой, capabilities сняты все, а
пространства имён — собственные. Поэтому агент не занимается ни изоляцией, ни
квотами: то и другое обеспечено снаружи, средствами ядра Linux, и повторять их
проверками в коде значило бы делать вид, что защита здесь.

Сеанс ровно один. Прежний надзиратель держал десяток сессий в одном процессе и
разделял их только именами каталогов — то есть не разделял никак. Теперь
граница изоляции совпадает с границей доверия: контейнер на читателя.

Агент не считает ресурсы и не отчитывается о них. Он выполняется в том же
контейнере, что и код читателя, и тот вправе его убить — они под одним
пользователем в одном пространстве процессов. Учёт ведёт брокер по данным
cgroup, которые изнутри подделать нельзя.
"""

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from fastapi import FastAPI, status
from fastapi.responses import StreamingResponse

from app.features.lab.outputs import ErrorOutput, InputOutput, LabOutput
from app.features.lab.sandbox.environment import sweep
from app.features.lab.sandbox.kernel import KernelHost
from app.features.lab.sandbox.orders import (
    AgentHealth,
    BindOrder,
    CommOrder,
    InputAccepted,
    InputOrder,
    RunOrder,
)
from app.features.lab.sandbox.protocol import KernelGoneError, output_of
from app.features.lab.schemas import (
    ExecutionDone,
    ExecutionOutputChunk,
    ExecutionResult,
    ExecutionStarted,
    ExecutionStatus,
)

# Готовые сообщения о том, чего читатель не писал: время вышло, ядро погибло.
TIMED_OUT: Final = ErrorOutput(ename="TimeoutError", evalue="истекло отведённое время")
KERNEL_DIED: Final = ErrorOutput(
    ename="KernelDied",
    evalue="Ядро остановилось — вероятно, кончилась память. Состояние сброшено.",
)


class Agent(KernelHost):
    """Единственное ядро этой песочницы."""

    async def execute(self, order: RunOrder) -> AsyncIterator[
        ExecutionStarted | ExecutionOutputChunk | ExecutionDone
    ]:
        """Считает ячейку, отдавая вывод по мере появления."""
        started = time.perf_counter()
        async with self._lock:
            await self._settle_quiet()
            process = await self._kernel()
            count = self._counts.get(order.session, 0) + 1
            self._counts[order.session] = count
            yield ExecutionStarted(execution_count=count)

            outputs: list[LabOutput] = []
            state: ExecutionStatus = "success"
            try:
                cell = {
                    "session": order.session,
                    "code": order.code,
                    "count": count,
                    "keep_state": order.keep_state,
                }
                async for message in self._converse(process, cell, order.timeout_ms):
                    if message.get("kind") == "done":
                        state = "error" if message.get("status") == "error" else "success"
                        continue
                    if message.get("kind") == "input":
                        # Просьба о вводе едет читателю, но в результат не
                        # попадает: ядро само напечатает приглашение вместе с
                        # ответом, и держать в результате ещё и просьбу
                        # значило бы показать её дважды.
                        self._awaiting = True
                        yield ExecutionOutputChunk(
                            output=InputOutput(prompt=str(message.get("prompt", ""))),
                        )
                        continue
                    output = output_of(message)
                    if output is not None:
                        outputs.append(output)
                        yield ExecutionOutputChunk(output=output)
            except TimeoutError:
                state = "timeout"
                for late in await self._interrupt(process):
                    outputs.append(late)
                    yield ExecutionOutputChunk(output=late)
                outputs.append(TIMED_OUT)
            except asyncio.CancelledError:
                self._stop(process)
                raise
            except KernelGoneError:
                state = "error"
                outputs.append(KERNEL_DIED)
                self._forget()

            self._awaiting = False
            sweep(process)
            yield ExecutionDone(
                result=ExecutionResult(
                    status=state,
                    outputs=outputs,
                    elapsed_ms=int((time.perf_counter() - started) * 1000),
                    execution_count=count,
                ),
            )

    async def deliver(self, order: CommOrder) -> ExecutionResult:
        """Отдаёт сообщение виджету и возвращает то, что ответило ядро.

        Ядра может не быть вовсе: читатель мог перезагрузить страницу или
        сессия могла истечь. Поднимать его ради сообщения бессмысленно —
        модели виджета в новом ядре нет, — поэтому пустое ядро означает
        честный отказ, а не молчание.
        """
        async with self._lock:
            if not self.alive:
                refusal = "ядро сессии не работает"
                raise KernelGoneError(refusal)
            process = await self._kernel()
            frame = {
                "session": order.session,
                "comm": {
                    "comm_id": order.comm_id,
                    "msg_type": order.msg_type,
                    "data": order.data,
                    "buffers": order.buffers,
                },
            }
            started = time.perf_counter()
            outputs: list[LabOutput] = []
            try:
                async for answer in self._converse(process, frame, order.timeout_ms):
                    output = output_of(answer)
                    if output is not None:
                        outputs.append(output)
            except TimeoutError:
                # Обработчик виджета завис. Ядро при этом остаётся живым:
                # прерывать его целиком из-за одного ползунка нельзя.
                outputs.append(
                    ErrorOutput(
                        ename="WidgetTimeout",
                        evalue="обработчик виджета не ответил за отведённое время",
                    ),
                )
            return ExecutionResult(
                status="error" if any(o.type == "error" for o in outputs) else "success",
                outputs=outputs,
                elapsed_ms=int((time.perf_counter() - started) * 1000),
                execution_count=self._counts.get(order.session, 0),
            )

    async def bind(self, order: BindOrder) -> ExecutionResult:
        """Кладёт присланный датафрейм в переменную сессии.

        Ядро поднимается, если его ещё нет: `%%sql` бывает первой ячейкой
        ноутбука, и требовать перед ней «любой другой код» было бы странно.
        """
        async with self._lock:
            await self._settle_quiet()
            process = await self._kernel()
            frame = {"session": order.session, "bind": {"name": order.name, "arrow": order.arrow}}
            started = time.perf_counter()
            outputs: list[LabOutput] = []
            try:
                async for answer in self._converse(process, frame, order.timeout_ms):
                    output = output_of(answer)
                    if output is not None:
                        outputs.append(output)
            except TimeoutError:
                outputs.append(
                    ErrorOutput(
                        ename="TimeoutError",
                        evalue="ядро не приняло датафрейм за отведённое время",
                    ),
                )
            except KernelGoneError:
                outputs.append(KERNEL_DIED)
                self._forget()
            return ExecutionResult(
                status="error" if any(o.type == "error" for o in outputs) else "success",
                outputs=outputs,
                elapsed_ms=int((time.perf_counter() - started) * 1000),
                execution_count=self._counts.get(order.session, 0),
            )


agent = Agent()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Гасит ядро при остановке агента."""
    try:
        yield
    finally:
        await agent.close()


app = FastAPI(
    title="Агент песочницы",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.post("/execute", summary="Выполнить ячейку")
async def execute(order: RunOrder) -> StreamingResponse:
    """Считает ячейку, отдавая ход выполнения построчным JSON."""

    async def lines() -> AsyncIterator[bytes]:
        async for chunk in agent.execute(order):
            yield chunk.model_dump_json().encode() + b"\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")


@app.post("/comm", summary="Передать сообщение виджету")
async def comm(order: CommOrder) -> ExecutionResult:
    """Доставляет сообщение виджету и отдаёт вывод его обработчика."""
    return await agent.deliver(order)


@app.post("/bind", summary="Положить датафрейм в переменную сессии")
async def bind(order: BindOrder) -> ExecutionResult:
    """Разворачивает поток Arrow в датафрейм и кладёт его под именем."""
    return await agent.bind(order)


@app.post("/input", summary="Ответить на ввод с клавиатуры")
async def answer(order: InputOrder) -> InputAccepted:
    """Отдаёт ядру то, что читатель набрал в ответ на `input()`."""
    return InputAccepted(delivered=await agent.answer(order.text))


@app.post("/reset", status_code=status.HTTP_204_NO_CONTENT, summary="Сбросить ядро")
async def reset() -> None:
    """Забывает состояние сессии."""
    await agent.reset()


@app.get("/health", summary="Проба песочницы")
async def health() -> AgentHealth:
    """Отвечает, пока агент принимает работу."""
    return AgentHealth(
        status="ok",
        busy=agent.busy,
        execution_count=agent.count,
        kernel=agent.alive,
    )
