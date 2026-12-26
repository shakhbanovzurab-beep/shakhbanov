"""Когда Гонец работает сам: после публикации и по расписанию.

Публикация не шлёт ничего сама — она ставит одну задачу сверки. Задача
выжидает полминуты: публикация `--all` и пара правок подряд сливаются в
один прогон, а сброс кэша фронтенда успевает дойти до страниц, которые потом
сверяются. Расписание раз в пятнадцать минут — страховка: повторяет
отложенное и подбирает то, что не дошло из-за недоступного брокера.

Ни один автоматический прогон не ставит `--bulk`: массовая отправка — только
команда человека с хоста.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

import httpx

from app.core import cache
from app.core.db import session_factory
from app.core.jobs import tracked
from app.core.logging import get_logger
from app.core.tasks import broker
from app.features.seo.indexnow import guard
from app.features.seo.indexnow.sync import IndexNowSync, Options

log = get_logger(__name__)

# Пауза перед сверкой, поставленной публикацией.
SETTLE_SECONDS: Final = 30
# Замок прогона: две сверки разом отправили бы одно и то же дважды.
LOCK_KEY: Final = "indexnow:lock"
LOCK_TTL_SECONDS: Final = 15 * 60
# Отметка «сверка уже поставлена»: вторая публикация в ту же минуту не
# добавляет в очередь вторую задачу.
_REQUESTED_KEY: Final = "indexnow:requested"
VERIFY_TIMEOUT: Final = httpx.Timeout(10.0)
SUBMIT_TIMEOUT: Final = httpx.Timeout(15.0)
USER_AGENT: Final = "shakhbanov.org-indexnow-check/1.0"


@asynccontextmanager
async def only_one() -> AsyncIterator[bool]:
    """`True` тому, кто занял замок прогона; недоступный Redis — `False`."""
    client = cache.client()
    try:
        taken = bool(await client.set(LOCK_KEY, "1", ex=LOCK_TTL_SECONDS, nx=True))
    except Exception as exc:  # noqa: BLE001 — без замка прогон пропускается
        log.warning("indexnow_lock_unavailable", error=type(exc).__name__)
        taken = False
    try:
        yield taken
    finally:
        if taken:
            try:
                await client.delete(LOCK_KEY)
            except Exception as exc:  # noqa: BLE001 — срок снимет замок сам
                log.warning("indexnow_unlock_failed", error=type(exc).__name__)


@asynccontextmanager
async def clients() -> AsyncIterator[tuple[httpx.AsyncClient, httpx.AsyncClient]]:
    """Клиент к своему сайту (без перехода по редиректам) и к узлу IndexNow."""
    async with (
        httpx.AsyncClient(
            timeout=VERIFY_TIMEOUT,
            follow_redirects=False,
            headers={"User-Agent": USER_AGENT},
        ) as site,
        httpx.AsyncClient(timeout=SUBMIT_TIMEOUT, follow_redirects=False) as api,
    ):
        yield site, api


async def run_once(options: Options | None = None) -> dict[str, object]:
    """Один прогон под замком — общий для задачи и для команды с хоста."""
    async with only_one() as mine:
        if not mine:
            return {"skipped": "прогон уже идёт"}
        async with session_factory() as session, clients() as (site, api):
            report = await IndexNowSync(session, site, api).run(options)
    return report.as_dict()


@broker.task(task_name="seo.indexnow_sync", schedule=[{"cron": "*/15 * * * *"}])
@tracked("seo.indexnow_sync")
async def sync_task(*, settle: bool = False) -> dict[str, object]:
    """Сверка карты сайта с журналом и отправка изменившегося."""
    refusal = guard.refusal()
    if refusal is not None:
        return {"refused": refusal}
    if settle:
        await asyncio.sleep(SETTLE_SECONDS)
        # Отметка снимается до прогона, а не после: правка, пришедшая во время
        # прогона, поставит следующую сверку, а не потеряется до расписания.
        try:
            await cache.client().delete(_REQUESTED_KEY)
        except Exception as exc:  # noqa: BLE001 — отметка истечёт сама
            log.warning("indexnow_request_clear_failed", error=type(exc).__name__)
    return await run_once()


async def request_sync(reason: str) -> None:
    """Ставит одну сверку после публикации; сама публикация от этого не зависит.

    Там, где отправлять нельзя (тестовый стенд, нет ключа), задача не
    ставится вовсе. Сбой Redis или брокера — не отказ публикации: сверка по
    расписанию подберёт изменение через четверть часа.
    """
    if guard.refusal() is not None:
        return
    try:
        first = await cache.client().set(
            _REQUESTED_KEY, reason, ex=SETTLE_SECONDS + 30, nx=True
        )
        if first:
            await sync_task.kiq(settle=True)
    except Exception as exc:  # noqa: BLE001 — публикация важнее уведомления
        log.warning("indexnow_enqueue_failed", reason=reason, error=type(exc).__name__)
