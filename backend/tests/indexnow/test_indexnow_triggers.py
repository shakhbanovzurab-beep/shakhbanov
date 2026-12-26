"""Кто запускает Гонца: публикация, расписание, человек — и чего никто из них не может."""

import pytest
from redis.asyncio import Redis

from app.core.config import settings
from app.features.seo.indexnow import cli, jobs
from app.features.seo.indexnow.sync import Options


@pytest.fixture
def queued(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    """Перехватывает постановку задачи в брокер."""
    calls: list[dict[str, object]] = []

    async def kiq(**kwargs: object) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(jobs.sync_task, "kiq", kiq)
    return calls


async def test_publication_on_the_test_host_queues_nothing(
    queued: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "allow_indexing", False)

    await jobs.request_sync("post:x")

    assert queued == []


@pytest.mark.usefixtures("production")
async def test_a_burst_of_publications_queues_one_settled_sync(
    queued: list[dict[str, object]],
) -> None:
    """Публикация `--all` не ставит по задаче на материал."""
    for slug in ("a", "b", "c"):
        await jobs.request_sync(f"post:{slug}")

    assert queued == [{"settle": True}]


@pytest.mark.usefixtures("production")
async def test_broken_broker_does_not_break_publication(monkeypatch: pytest.MonkeyPatch) -> None:
    async def kiq(**kwargs: object) -> None:
        del kwargs
        raise ConnectionError("брокер лежит")

    monkeypatch.setattr(jobs.sync_task, "kiq", kiq)

    await jobs.request_sync("post:x")


async def test_scheduled_task_is_silent_where_sending_is_forbidden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "allow_indexing", False)

    report = await jobs.sync_task.original_func()

    assert "refused" in report


async def test_only_one_run_at_a_time(redis_client: Redis) -> None:
    await redis_client.set(jobs.LOCK_KEY, "1")

    assert await jobs.run_once() == {"skipped": "прогон уже идёт"}


@pytest.mark.usefixtures("production")
async def test_automatic_runs_never_ask_for_bulk(monkeypatch: pytest.MonkeyPatch) -> None:
    """Флаг массовой отправки ставит только команда человека."""
    seen: list[Options | None] = []

    async def run_once(options: Options | None = None) -> dict[str, object]:
        seen.append(options)
        return {}

    async def no_sleep(seconds: float) -> None:
        del seconds

    monkeypatch.setattr(jobs, "run_once", run_once)
    monkeypatch.setattr(jobs.asyncio, "sleep", no_sleep)

    await jobs.sync_task.original_func()
    await jobs.sync_task.original_func(settle=True)

    assert seen == [None, None]
    assert not Options().bulk


async def test_legacy_without_bulk_is_refused_by_the_command() -> None:
    assert await cli.sync(bulk=False, legacy=True) == cli.REFUSED


async def test_seed_is_refused_outside_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "site_url", "https://test.shakhbanov.org")

    assert await cli.seed() == cli.REFUSED
