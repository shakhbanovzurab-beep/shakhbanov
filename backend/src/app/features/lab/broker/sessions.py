"""Маршруты сессии: ячейка, сообщение виджету, каталог, датафрейм, ввод и установка.

Всё, что читатель делает в своей песочнице, проходит здесь. Отчёты о стенде и
сборка приложения — в `server.py`.
"""

import contextlib
from collections.abc import AsyncIterator
from typing import Final

import httpx
from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse

from app.features.lab.broker import disk
from app.features.lab.broker.broker import BrokerDep
from app.features.lab.broker.installation import install_stream
from app.features.lab.broker.magic import install_request
from app.features.lab.broker.schemas import (
    BindRequest,
    CatalogRequest,
    CommRequest,
    ExecuteRequest,
    InputAccepted,
    InputAnswer,
    InstallRequest,
    InstallResponse,
)
from app.features.lab.limits import INPUT_WAIT_SECONDS
from app.features.lab.schemas import ExecutionResult

router = APIRouter()

# Сколько ждать доставки ответа на `input()`. Это запись одной строки в
# канал уже поднятого ядра: дольше секунд — значит, песочницы нет.
ANSWER_TIMEOUT_SECONDS: Final = 10.0


class SessionGoneError(RuntimeError):
    """Сессии уже нет: ядро остыло, а с ним и модели виджетов."""


@router.post("/execute", summary="Выполнить ячейку в песочнице сессии")
async def execute(order: ExecuteRequest, hand: BrokerDep) -> StreamingResponse:
    """Поднимает песочницу при надобности и пересылает в неё ячейку."""

    packages = install_request(order.code)

    await hand.acquire()
    try:
        sandbox = await hand.ensure(order.owner, order.flavor)
        if packages is not None:
            # Установка идёт в другом контейнере и минутами, а не секундами:
            # держать под ней место в очереди исполнения незачем.
            hand.release()
            return StreamingResponse(
                install_stream(hand, sandbox, packages),
                media_type="application/x-ndjson",
            )
    except BaseException:
        hand.release()
        raise

    payload = {
        # Сессия едет в ядро: там она превращается в область видимости.
        # Контейнер один на читателя и язык, а блоков у него десяток.
        "session": order.session,
        "code": order.code,
        "keep_state": order.keep_state,
        "timeout_ms": order.timeout_ms,
    }

    async def lines() -> AsyncIterator[bytes]:
        try:
            async with hand.client(sandbox).stream(
                "POST",
                "/execute",
                json=payload,
                # Прибавка не про сеть, а про человека: ячейка вправе
                # остановиться на `input()` и ждать, пока читатель наберёт
                # ответ. Без этого запаса поток рвался бы посреди вопроса.
                timeout=order.timeout_ms / 1000 + 30 + INPUT_WAIT_SECONDS,
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        yield line.encode() + b"\n"
        finally:
            hand.release()

    return StreamingResponse(lines(), media_type="application/x-ndjson")


@router.post("/comm", summary="Передать сообщение виджету сессии")
async def comm(order: CommRequest, hand: BrokerDep) -> ExecutionResult:
    """Доставляет сообщение виджету в уже поднятую песочницу.

    Песочница здесь не поднимается: модель виджета живёт в ядре, и в новом
    ядре её нет. Если сессия остыла, честнее сказать об этом, чем отдать
    сообщение в пустоту.
    """
    sandbox = await hand.park.find(order.owner, order.flavor)
    if sandbox is None:
        message = "сессия виджета уже закрыта"
        raise SessionGoneError(message)
    hand.guard(sandbox, order.owner)

    await hand.acquire()
    try:
        answer = await hand.client(sandbox).post(
            "/comm",
            json={
                "session": order.session,
                "comm_id": order.comm_id,
                "msg_type": order.msg_type,
                "data": order.data,
                "buffers": order.buffers,
                "timeout_ms": order.timeout_ms,
            },
            timeout=order.timeout_ms / 1000 + 15,
        )
    finally:
        hand.release()
    if answer.status_code >= httpx.codes.BAD_REQUEST:
        message = "сессия виджета уже закрыта"
        raise SessionGoneError(message)
    return ExecutionResult.model_validate(answer.json())


@router.post("/catalog", status_code=status.HTTP_204_NO_CONTENT, summary="Каталог наборов читателю")
async def catalog(order: CatalogRequest) -> None:
    """Кладёт каталог наборов в общий каталог читателя.

    Песочницы здесь не нужно: каталог лежит рядом с результатами `lab.put`, а
    тот том монтируется на читателя, а не на сессию. Поэтому каталог может
    приехать и до первой ячейки, и во время неё — точка монтирования живая.
    """
    disk.write_catalog(order.owner, order.payload)


@router.post("/bind", summary="Положить датафрейм в сессию")
async def bind(order: BindRequest, hand: BrokerDep) -> ExecutionResult:
    """Отдаёт песочнице результат запроса, посчитанный на учебной базе.

    Песочница поднимается, если её ещё нет: `%%sql` бывает первой ячейкой
    ноутбука. Место в очереди исполнения занимается, как и на ячейку: разбор
    потока Arrow и создание датафрейма — это работа ядра, а не пересылка.
    """
    await hand.acquire()
    try:
        sandbox = await hand.ensure(order.owner, order.flavor)
        answer = await hand.client(sandbox).post(
            "/bind",
            json={
                "session": order.session,
                "name": order.name,
                "arrow": order.arrow,
                "timeout_ms": order.timeout_ms,
            },
            timeout=order.timeout_ms / 1000 + 30,
        )
    finally:
        hand.release()
    if answer.status_code >= httpx.codes.BAD_REQUEST:
        message = "песочница не приняла данные"
        raise SessionGoneError(message)
    return ExecutionResult.model_validate(answer.json())


@router.post("/input", summary="Ответить на ввод с клавиатуры")
async def answer(order: InputAnswer, hand: BrokerDep) -> InputAccepted:
    """Отдаёт ответ читателя ячейке, которая его ждёт.

    Место в очереди исполнения здесь не занимается, и это не экономия: ячейка,
    ждущая ответа, держит своё место сама. Занять второе значило бы запереть
    стенд намертво — все места заняты ждущими, и ни один ответ не проходит.
    """
    sandbox = await hand.park.find(order.owner, order.flavor)
    if sandbox is None:
        message = "сессия уже закрыта"
        raise SessionGoneError(message)
    hand.guard(sandbox, order.owner)

    answered = await hand.client(sandbox).post(
        "/input",
        json={"text": order.text},
        timeout=ANSWER_TIMEOUT_SECONDS,
    )
    if answered.status_code >= httpx.codes.BAD_REQUEST:
        message = "сессия уже закрыта"
        raise SessionGoneError(message)
    return InputAccepted.model_validate(answered.json())


@router.post("/install", summary="Поставить пакеты в окружение сессии")
async def install(order: InstallRequest, hand: BrokerDep) -> InstallResponse:
    """Ставит пакеты отдельным контейнером и сбрасывает ядро сессии."""
    sandbox = await hand.ensure(order.owner, order.flavor)
    report = await hand.installer.install(sandbox, order.packages)
    # Ядро сбрасывается: иначе уже импортированный старый пакет остался бы в
    # памяти, и читатель видел бы прежнюю версию после установки новой.
    with contextlib.suppress(httpx.HTTPError):
        await hand.client(sandbox).post("/reset", timeout=10)
    return InstallResponse(
        packages=report.packages,
        bytes_written=report.bytes_written,
        elapsed_ms=report.elapsed_ms,
    )
