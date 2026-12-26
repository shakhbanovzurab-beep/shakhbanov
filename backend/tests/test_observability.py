"""Наблюдаемость: идентификатор запроса, метрики, готовность.

Аудит нашёл на живом стенде пять неисправностей сразу — диск на 97%, 79%
комментариев в премодерации, ни разу не собранный семантический индекс, ни
разу не обученный рекомендатель и пятисотку на чтении диалога, — и ни одна из
них не была видна. `/health` всё это время отвечал двухсоткой, оба контейнера
считались здоровыми.
"""

import time

import pytest
from httpx import AsyncClient
from redis.asyncio import Redis

from app.core import metrics
from app.core.config import settings
from app.core.jobs import last_success, mark_success, tracked
from app.core.middleware import REQUEST_ID_HEADER
from app.main import WATCHED_JOBS

API = "/api/v1"


# --- Идентификатор запроса ---


async def test_response_carries_a_request_id(client: AsyncClient) -> None:
    """Ответ несёт идентификатор: по нему склеиваются записи всех слоёв."""
    response = await client.get("/health")

    assert response.headers.get(REQUEST_ID_HEADER)


async def test_incoming_request_id_is_kept(client: AsyncClient) -> None:
    """Идентификатор от прокси не переписывается: цепочка сохраняется."""
    response = await client.get("/health", headers={REQUEST_ID_HEADER: "abc-123"})

    assert response.headers[REQUEST_ID_HEADER] == "abc-123"


async def test_hostile_request_id_is_sanitised(client: AsyncClient) -> None:
    """Значение приходит извне и уходит в журнал: мусор в нём недопустим."""
    response = await client.get("/health", headers={REQUEST_ID_HEADER: 'a"b\nc' + "x" * 200})

    value = response.headers[REQUEST_ID_HEADER]
    assert '"' not in value
    assert "\n" not in value
    assert len(value) <= 64


# --- Метрики ---


async def test_metrics_endpoint_reports_requests(client: AsyncClient) -> None:
    """Запросы попадают в счётчик."""
    await client.get("/health")

    body = (await client.get("/metrics")).text

    assert "shk_http_requests_total" in body
    assert "shk_http_request_duration_seconds" in body


async def test_metrics_use_route_templates_not_paths(client: AsyncClient) -> None:
    """В метке маршрута шаблон, а не адрес конкретной статьи.

    Иначе у счётчика появляется по временному ряду на материал, и хранилище
    метрик ложится раньше сайта.
    """
    await client.get(f"{API}/posts/nonexistent-slug")

    body = (await client.get("/metrics")).text

    assert "/posts/{slug}" in body
    assert "nonexistent-slug" not in body


async def test_metrics_can_be_closed_by_a_token(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Внутренняя сеть — не аутентификация: токен проверяется, когда задан."""
    monkeypatch.setattr(metrics, "metrics_token", lambda: "s3cr3t-token")

    denied = await client.get("/metrics")
    allowed = await client.get("/metrics", headers={"Authorization": "Bearer s3cr3t-token"})

    assert denied.status_code == 403
    assert allowed.status_code == 200


# --- Отметки фоновых задач ---


async def test_tracked_job_records_its_success(redis_client: Redis) -> None:
    """Успешная задача оставляет отметку времени."""
    del redis_client

    @tracked("test.job")
    async def work() -> str:
        return "готово"

    assert await work() == "готово"

    moment = await last_success("test.job")
    assert moment is not None
    assert abs(moment - time.time()) < 60


async def test_failed_job_leaves_no_success_mark(redis_client: Redis) -> None:
    """Упавшая задача не выглядит выполненной."""
    del redis_client

    @tracked("test.broken")
    async def work() -> None:
        message = "провал"
        raise RuntimeError(message)

    with pytest.raises(RuntimeError):
        await work()

    assert await last_success("test.broken") is None


# --- Готовность ---


async def test_readiness_is_degraded_when_jobs_never_ran(client: AsyncClient) -> None:
    """Ни разу не выполнявшаяся задача по расписанию — это не «ок».

    Ровно это состояние держалось на стенде: планировщик не был развёрнут,
    обе задачи не выполнялись ни разу, и ничто об этом не сообщало.
    """
    response = await client.get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert all(body["checks"]["jobs"][job] == "never" for job in WATCHED_JOBS)


async def test_readiness_is_ok_when_jobs_are_fresh(
    client: AsyncClient,
    redis_client: Redis,
) -> None:
    """Свежие задачи и живые зависимости дают готовность."""
    del redis_client
    now = time.time()
    for job in WATCHED_JOBS:
        await mark_success(job, now)

    response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_readiness_notices_stale_jobs(
    client: AsyncClient,
    redis_client: Redis,
) -> None:
    """Задача, переставшая выполняться, видна по возрасту отметки."""
    del redis_client
    stale = time.time() - settings.job_staleness_seconds - 60
    for job in WATCHED_JOBS:
        await mark_success(job, stale)

    response = await client.get("/health/ready")

    assert response.status_code == 503
    assert all(
        response.json()["checks"]["jobs"][job].startswith("stale:") for job in WATCHED_JOBS
    )


async def test_liveness_stays_simple(client: AsyncClient) -> None:
    """Живость не зависит от фоновых задач: ею балансировщик решает про трафик."""
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
