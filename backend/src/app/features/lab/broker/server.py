"""Брокер песочниц: единственный привилегированный компонент системы.

У брокера есть сокет Docker, а сокет Docker равносилен root на хосте. Поэтому
поверхность у него нарочно крошечная: поднять песочницу, убрать песочницу,
переслать в неё ячейку, поставить пакеты, отчитаться о состоянии. Ни одно поле
конфигурации контейнера не собирается из пользовательского ввода — подробности
в `recipe.py`.

Брокер не смотрит наружу. Он слушает unix-сокет на томе, общем только с API;
сетевого адреса у него нет. Скомпрометированный API получает не больше, чем
даёт этот интерфейс, а песочница не получает и его.

Очередь ограничена и с отказом, а не с ожиданием. Читатель, которому не
хватило места, узнаёт об этом за секунды и словами; молчаливое ожидание перед
кнопкой «Выполнить» хуже честного «занято».
"""

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, Path, Request, status
from fastapi.responses import JSONResponse

from app.core.logging import configure_logging, get_logger
from app.features.lab.broker import sandbox as sandbox_state
from app.features.lab.broker.broker import BrokerDep, broker
from app.features.lab.broker.installer import InstallError
from app.features.lab.broker.layout import PACKAGES_ROOT, RUN_ROOT, Flavor
from app.features.lab.broker.sandbox import CapacityError
from app.features.lab.broker.schemas import (
    BrokerHealth,
    SandboxUsage,
    SandboxView,
)
from app.features.lab.broker.sessions import SessionGoneError, router
from app.features.lab.limits import (
    MAX_SANDBOXES,
    MEMORY_FLOOR_MB,
    QUEUE_DEPTH,
    REAP_INTERVAL_SECONDS,
    SANDBOX_ESTIMATE_MB,
)
from app.features.lab.requirements import RequirementError

log = get_logger(__name__)

SessionPath = Annotated[str, Path(min_length=1, max_length=128)]


def _volume_size(sandbox_id: str) -> int:
    """Сколько занимает том пакетов сессии, в байтах."""
    root = PACKAGES_ROOT / sandbox_id
    if not root.exists():
        return 0
    return sum(item.stat().st_size for item in root.rglob("*") if item.is_file())


async def _reaper() -> None:
    """Фоновый сборщик: ходит по расписанию, а не по требованию."""
    while True:
        await asyncio.sleep(REAP_INTERVAL_SECONDS)
        try:
            await broker.reap()
        except Exception as error:  # noqa: BLE001 — сборщик обязан пережить всё
            log.warning("lab_reap_failed", error=type(error).__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Поднимает сборщик и прибирает за собой при остановке."""
    configure_logging()
    RUN_ROOT.mkdir(parents=True, exist_ok=True)
    # Уборка при старте: после падения брокера остаются и контейнеры, и
    # каталоги, и никто, кроме него, о них не знает.
    with contextlib.suppress(Exception):
        await broker.park.orphans()
    task = asyncio.create_task(_reaper())
    log.info("lab_broker_started", capacity=MAX_SANDBOXES)
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        await broker.close()
        log.info("lab_broker_stopped")


app = FastAPI(
    title="Брокер песочниц учебной среды",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.include_router(router)


@app.delete(
    "/sandboxes/{owner}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Убрать песочницу читателя",
)
async def drop(owner: SessionPath, hand: BrokerDep, flavor: Flavor = "python") -> None:
    """Гасит песочницу вместе с томом пакетов."""
    sandbox = await hand.park.find(owner, flavor)
    if sandbox is not None:
        await hand.forget(sandbox)


@app.get("/usage/{owner}", summary="Потребление песочницы читателя")
async def usage(owner: SessionPath, hand: BrokerDep, flavor: Flavor = "python") -> SandboxUsage:
    """Сколько израсходовала песочница читателя. По ней списываются квоты.

    Данные берутся у cgroup и с файловой системы, а не у агента: агент живёт в
    том же контейнере, что и код читателя, и тот вправе ответить что угодно.
    """
    sandbox = await hand.park.find(owner, flavor)
    if sandbox is None:
        return SandboxUsage(cpu_seconds=0.0, memory_bytes=0.0, packages_bytes=0)
    measured = await hand.park.usage(sandbox)
    return SandboxUsage(
        cpu_seconds=measured.get("cpu_seconds", 0.0),
        memory_bytes=measured.get("memory_bytes", 0.0),
        packages_bytes=await asyncio.to_thread(_volume_size, sandbox.id),
    )


@app.get("/sandboxes", summary="Живые песочницы стенда")
async def sandboxes(hand: BrokerDep) -> list[SandboxView]:
    """Отчёт для сверки и метрик."""
    wall = time.time()
    views: list[SandboxView] = []
    for sandbox in await hand.park.alive():
        usage = await hand.park.usage(sandbox)
        views.append(
            SandboxView(
                id=sandbox.id,
                key=sandbox.key,
                owner=sandbox.owner,
                uid=sandbox.uid,
                age_seconds=wall - sandbox.born,
                idle_seconds=hand.idle(sandbox.id),
                cpu_seconds=usage.get("cpu_seconds", 0.0),
                memory_bytes=usage.get("memory_bytes", 0.0),
                memory_peak_bytes=usage.get("memory_peak_bytes", 0.0),
            ),
        )
    return views


@app.post("/reap", summary="Сборка просроченных песочниц")
async def reap(hand: BrokerDep) -> dict[str, int]:
    """Запускает сборку вне расписания. Нужна проверкам и разбору инцидентов."""
    return {"removed": await hand.reap()}


@app.get("/health", summary="Проба брокера")
async def health(hand: BrokerDep) -> BrokerHealth:
    """Отвечает, пока брокер принимает работу."""
    alive = await hand.park.alive()
    free = sandbox_state.available_mb()
    return BrokerHealth(
        status="ok",
        sandboxes=len(alive),
        capacity=MAX_SANDBOXES,
        running=len(alive),
        queue_depth=QUEUE_DEPTH,
        queue_waiting=hand.waiting,
        cleanup_failures=sandbox_state.cleanup_failures,
        memory_available_mb=free,
        # Сколько песочниц ещё поместится. Считается по памяти, а не по
        # счётчику: он предохранитель, а границу ставит хост.
        room=min(
            MAX_SANDBOXES - len(alive),
            max((free - MEMORY_FLOOR_MB) // SANDBOX_ESTIMATE_MB, 0),
        ),
    )


def _refusal(code: str, message: str, http: int) -> JSONResponse:
    """Отказ в том же виде, в каком его отдаёт остальное API."""
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=http)


@app.exception_handler(CapacityError)
async def _capacity(_: Request, error: Exception) -> JSONResponse:
    """Мест нет — это 503, а не пятисотка и не «песочница не настроена»."""
    return _refusal("lab_busy", str(error), status.HTTP_503_SERVICE_UNAVAILABLE)


@app.exception_handler(RequirementError)
async def _requirement(_: Request, error: Exception) -> JSONResponse:
    """Имя пакета не разобралось: это ошибка читателя, а не сбой."""
    return _refusal("lab_bad_package", str(error), status.HTTP_400_BAD_REQUEST)


@app.exception_handler(InstallError)
async def _install_failed(_: Request, error: Exception) -> JSONResponse:
    """Установка не удалась: причина адресована читателю."""
    return _refusal("lab_install_failed", str(error), status.HTTP_422_UNPROCESSABLE_CONTENT)


@app.exception_handler(SessionGoneError)
async def _gone(_request: Request, error: Exception) -> JSONResponse:
    """Сессия виджета закрыта: сообщению некуда ехать."""
    return _refusal("lab_session_gone", str(error), status.HTTP_409_CONFLICT)


@app.exception_handler(PermissionError)
async def _foreign(_: Request, error: Exception) -> JSONResponse:
    """Чужая песочница."""
    return _refusal("lab_session_foreign", str(error), status.HTTP_403_FORBIDDEN)
