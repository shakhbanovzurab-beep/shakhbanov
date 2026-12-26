"""Точка входа приложения shakhbanov.org."""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from typing import Annotated, Any

from fastapi import FastAPI, Header, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy import text

from app.api import api_router, seo_router_root
from app.core import alerts, cache, metrics, middleware, telegram
from app.core.cache import close_redis
from app.core.config import settings
from app.core.db import dispose_engine, engine
from app.core.deps import SessionDep
from app.core.errors import PermissionDeniedError, register_error_handlers
from app.core.events_bus import event_bus
from app.core.jobs import last_success
from app.core.logging import configure_logging, get_logger
from app.core.observability import setup_observability
from app.core.tasks import broker
from app.core.vectors import close_qdrant
from app.features.lab import metrics as lab_metrics
from app.features.lab.execution import registry as lab_registry
from app.features.lab.execution.registry import close_runners as close_lab_runners
from app.features.lab.limits import WORKSPACE_SWEEP_SECONDS
from app.features.lab.workspaces import keep_clean
from app.features.leo.graph.checkpoint import close_checkpointer, open_checkpointer
from app.features.leo.llm import close_llm_client
from app.features.media.service import close_storage_client
from app.features.payments.private_s3 import close_bucket_client
from app.features.payments.tbank.client import close_client as close_tbank_client
from app.shared import turnstile
from app.shared.moderation import close_guard_client

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Поднимает и корректно гасит внешние соединения."""
    configure_logging()
    await event_bus.connect()
    # API — клиент очереди, а не воркер: без startup брокер не умеет ставить
    # задачи, и письма было бы некому отправлять.
    if not broker.is_worker_process:
        await broker.startup()
    # Снимок парка песочниц в метрики: без него деградация учебной среды
    # видна только по жалобе читателя.
    watcher = asyncio.create_task(lab_metrics.watch())
    # Личные копии учебных баз живут сутки. Уборщик поднимается вместе с
    # приложением: копия — объект кластера, и без него она осталась бы
    # навсегда, заняв место следующего читателя.
    sweeper = asyncio.create_task(
        keep_clean(lab_registry.workspaces(), WORKSPACE_SWEEP_SECONDS),
    )
    # Чекпоинтер графа Leo. Без него агент работает, но прерванный ход не
    # доигрывается: обрыв связи и перезапуск API начинают вопрос заново.
    # Поэтому недоступность пула — предупреждение, а не отказ старта: чат без
    # возобновления лучше, чем сайт, который не поднялся.
    try:
        await open_checkpointer()
    except Exception as exc:  # noqa: BLE001 — деградация вместо отказа старта
        log.warning("leo_checkpointer_unavailable", error=type(exc).__name__)
    log.info("app_started", environment=settings.environment)
    try:
        yield
    finally:
        watcher.cancel()
        sweeper.cancel()
        with suppress(asyncio.CancelledError):
            await watcher
        with suppress(asyncio.CancelledError):
            await sweeper
        if not broker.is_worker_process:
            await broker.shutdown()
        await event_bus.close()
        await close_redis()
        await close_checkpointer()
        await close_lab_runners()
        await close_llm_client()
        await close_guard_client()
        await turnstile.close_client()
        await telegram.close_client()
        await close_storage_client()
        await close_tbank_client()
        await close_bucket_client()
        await close_qdrant()
        await dispose_engine()
        log.info("app_stopped")


app = FastAPI(
    title=settings.project_name,
    version="0.1.0",
    description="AI-first API блога: материалы, рекомендации и агент Leo",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Rec-Request-Id", middleware.REQUEST_ID_HEADER],
)
# Идентификатор запроса и потолок тела ставятся последними, то есть снаружи:
# слишком большой запрос отсекается до того, как его увидит что-либо ещё, а
# идентификатор существует уже к моменту первой записи в журнал.
middleware.install(app)

register_error_handlers(app)
setup_observability(app)
app.include_router(api_router)
# sitemap.xml, rss.xml и robots.txt обязаны лежать в корне домена.
app.include_router(seo_router_root)
# Приёмник тревог: снаружи не проксируется, закрыт токеном.
app.include_router(alerts.router)


# HEAD наравне с GET: проба живости — первое, чем балансировщик и внешний
# мониторинг проверяют хост, и оба спрашивают её без тела. FastAPI регистрирует
# на @app.get только GET и отвечает на HEAD 405; для эндпоинта, существующего
# ради машин, это отказ отвечать тому, ради кого он написан.
@app.api_route("/health", methods=["GET", "HEAD"], tags=["service"], summary="Проверка живости")
async def health() -> dict[str, str]:
    """Лёгкая проба для балансировщика и Docker healthcheck."""
    return {"status": "ok", "environment": settings.environment}


@app.get("/metrics", tags=["service"], summary="Метрики Prometheus", include_in_schema=False)
async def prometheus_metrics(
    authorization: Annotated[str | None, Header()] = None,
) -> Response:
    """Срез метрик процесса.

    Наружу адрес не проксируется: в конфигурации Caddy перечислены только
    машинные форматы и `/api/*`, поэтому снаружи `/metrics` упирается в 404
    фронтенда. Токен всё равно проверяется, когда задан, — внутренняя сеть не
    аутентификация.
    """
    expected = metrics.metrics_token()
    if expected and authorization != f"Bearer {expected}":
        raise PermissionDeniedError("Метрики закрыты токеном", code="metrics_forbidden")

    pool = engine.pool
    metrics.set_pool_gauges(
        checked_in=getattr(pool, "checkedin", lambda: 0)(),
        checked_out=getattr(pool, "checkedout", lambda: 0)(),
        overflow=getattr(pool, "overflow", lambda: 0)(),
    )
    body, content_type = metrics.render()
    return Response(content=body, media_type=content_type, status_code=status.HTTP_200_OK)


# Задачи, чья свежесть означает, что система работает целиком. Их отсутствие
# ничем себя не проявляло: планировщик не был развёрнут, обе не выполнялись ни
# разу, `post_chunks` и `model_versions` оставались пустыми — и `/health`
# отвечал двухсоткой всё это время.
WATCHED_JOBS = (
    "search.reindex",
    "recsys.train",
    # Рассылка дайджеста и уборка ленты уведомлений. Обе появились вместе с
    # кабинетом, и обе отказывают молча: письмо, которое не ушло, ничем себя
    # не проявляет, а таблица уведомлений просто растёт. Задача просыпается
    # чаще порога протухания, поэтому её отсутствие видно пробе готовности.
    "users.digest",
    "notifications.purge",
)


@app.api_route(
    "/health/ready",
    methods=["GET", "HEAD"],
    tags=["service"],
    summary="Готовность к работе",
)
async def readiness(session: SessionDep) -> Response:
    """Проба готовности: зависимости отвечают, фоновые задачи не протухли.

    Отличается от `/health` намеренно. Живость говорит «процесс не завис» —
    ею балансировщик решает, слать ли трафик. Готовность говорит «система
    делает то, что обещает», и ею занимается тревога: именно она обязана была
    заметить, что семантический индекс не собирался ни разу.
    """
    checks: dict[str, Any] = {}
    healthy = True

    try:
        # Через ту же зависимость, что и запросы приложения: проба обязана
        # проверять соединение, которым пользуется сайт, а не соседнее.
        await session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001 — проба обязана ответить, а не упасть
        checks["database"] = type(exc).__name__
        healthy = False

    try:
        await cache.client().ping()
        checks["cache"] = "ok"
    except Exception as exc:  # noqa: BLE001 — проба обязана ответить, а не упасть
        checks["cache"] = type(exc).__name__
        healthy = False

    now = time.time()
    jobs: dict[str, str] = {}
    for job in WATCHED_JOBS:
        moment = await last_success(job)
        if moment is None:
            jobs[job] = "never"
            healthy = False
        elif now - moment > settings.job_staleness_seconds:
            jobs[job] = f"stale:{int(now - moment)}s"
            healthy = False
        else:
            jobs[job] = "fresh"
    checks["jobs"] = jobs

    return Response(
        content=json.dumps({"status": "ok" if healthy else "degraded", "checks": checks}),
        media_type="application/json",
        status_code=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
    )
