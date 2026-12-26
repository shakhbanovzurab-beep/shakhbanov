"""Обход очереди доставок: захват, решение, отправка, итог.

Захват и отправка разведены по транзакциям намеренно. Пачка захватывается
коротким `UPDATE … FOR UPDATE SKIP LOCKED`, который сдвигает время следующей
попытки на срок аренды, и сразу фиксируется: второй воркер, проснувшийся
одновременно, возьмёт другие строки, а упавший воркер не заблокирует их
навсегда — по истечении аренды строки снова в очереди. Сеть идёт вне
транзакции: держать блокировку строк, пока служба доставки думает, значит
ставить в очередь всех остальных.
"""

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

import httpx
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import affected_rows
from app.core.logging import get_logger
from app.features.notifications.push.categories import allows
from app.features.notifications.push.context import Item, load, subjects
from app.features.notifications.push.devices import Device, open_sealed
from app.features.notifications.push.message import PushMessage, compose
from app.features.notifications.push.models import PushDelivery, PushSubscription
from app.features.notifications.push.sender import Outcome, Result, new_client, send
from app.shared.enums import PushStatus

log = get_logger(__name__)

BATCH: Final = 200
# Срок аренды захваченной строки: дольше любой разумной пачки отправок.
LEASE: Final = timedelta(minutes=2)
MAX_ATTEMPTS: Final = 5
# Пауза перед повтором: 30 с, 2 мин, 8 мин, 32 мин — и потолок в час.
BACKOFF_BASE_SECONDS: Final = 30
BACKOFF_CAP: Final = timedelta(hours=1)
# Уведомление старше этого не отправляется вовсе: оно лежит в колокольчике,
# а экран блокировки показал бы вчерашний ответ как свежий.
MAX_AGE: Final = timedelta(hours=24)
# Сколько push в час получает одно устройство. Защита от шквала, а не
# редакционная норма: оживлённое обсуждение — это десятки голосов за час,
# и сверх предела событие остаётся в колокольчике, не звеня.
HOURLY_CAP: Final = 20
# Сколько отправок одновременно. Службы доставки держат и больше, но
# пачка уходит за секунды и так.
CONCURRENCY: Final = 16


@dataclass(slots=True)
class Report:
    """Итог прохода: числа для журнала и для отметки задачи."""

    sent: int = 0
    retried: int = 0
    failed: int = 0
    skipped: int = 0
    devices_removed: int = 0
    claimed: int = 0
    gone: set[UUID] = field(default_factory=set)

    def as_dict(self) -> dict[str, int]:
        """Числа без служебных множеств."""
        return {
            "sent": self.sent,
            "retried": self.retried,
            "failed": self.failed,
            "skipped": self.skipped,
            "devices_removed": self.devices_removed,
        }


async def claim(session: AsyncSession, limit: int = BATCH) -> list[UUID]:
    """Захватывает пачку созревших доставок и сразу фиксирует захват."""
    due = (
        select(PushDelivery.id)
        .where(
            PushDelivery.status == PushStatus.PENDING, PushDelivery.next_attempt_at <= func.now()
        )
        .order_by(PushDelivery.next_attempt_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    claimed = await session.scalars(
        update(PushDelivery)
        .where(PushDelivery.id.in_(due.scalar_subquery()))
        .values(attempts=PushDelivery.attempts + 1, next_attempt_at=func.now() + LEASE)
        .returning(PushDelivery.id),
    )
    ids = list(claimed.all())
    await session.commit()
    return ids


async def run(session: AsyncSession, client: httpx.AsyncClient, limit: int = BATCH) -> Report:
    """Один проход: захватить, решить, отправить, записать итог."""
    report = Report()
    ids = await claim(session, limit)
    report.claimed = len(ids)
    if not ids:
        return report
    items = await load(session, ids)
    sent_recently = await _sent_last_hour(session, {i.subscription.id for i in items})
    texts = await subjects(session, items)
    now = datetime.now(UTC)

    outgoing: list[tuple[Item, asyncio.Task[Result]]] = []
    gate = asyncio.Semaphore(CONCURRENCY)
    async with asyncio.TaskGroup() as group:
        for item in items:
            reason = _reason_to_skip(item, now, sent_recently)
            if reason == "revoked":
                report.gone.add(item.subscription.id)
                continue
            if reason is not None:
                _settle(item.delivery, PushStatus.SKIPPED, reason)
                report.skipped += 1
                continue
            device = open_sealed(item.subscription.sealed)
            if device is None:
                report.gone.add(item.subscription.id)
                continue
            sent_recently[item.subscription.id] = sent_recently.get(item.subscription.id, 0) + 1
            message = compose(item.notification, texts[item.notification.id])
            outgoing.append((item, group.create_task(_guarded(gate, client, device, message))))

    for item, task in outgoing:
        _apply(item, task.result(), now, report)
    if report.gone:
        # Сначала записываются итоги: устройство, получившее в этой же пачке
        # и удачную доставку, и отказ «подписки нет», иначе обновлялось бы
        # уже после своего удаления.
        await session.flush()
        removed = await session.execute(
            delete(PushSubscription).where(PushSubscription.id.in_(report.gone)),
        )
        report.devices_removed = affected_rows(removed)
    await session.commit()
    return report


async def _guarded(
    gate: asyncio.Semaphore,
    client: httpx.AsyncClient,
    device: Device,
    message: PushMessage,
) -> Result:
    """Отправка под ограничением одновременности."""
    async with gate:
        return await send(client, device.endpoint, device.keys, message)


def _reason_to_skip(item: Item, now: datetime, sent_recently: dict[UUID, int]) -> str | None:
    """Почему эту доставку отправлять не нужно — или `None`, если нужно."""
    if not item.user.is_active or item.subscription.token_version != item.user.token_version:
        return "revoked"
    if item.notification.read_at is not None:
        # Прочитано на сайте раньше, чем дошла очередь: звонить уже не о чем.
        return "read"
    if item.notification.created_at < now - MAX_AGE:
        return "stale"
    if not allows(item.settings, item.notification.kind):
        return "category_off"
    if sent_recently.get(item.subscription.id, 0) >= HOURLY_CAP:
        return "rate_limited"
    return None


def _apply(item: Item, result: Result, now: datetime, report: Report) -> None:
    """Записывает итог отправки в доставку и устройство."""
    delivery, device = item.delivery, item.subscription
    if result.outcome is Outcome.SENT:
        _settle(delivery, PushStatus.SENT, None)
        delivery.sent_at = now
        device.last_success_at, device.failures = now, 0
        report.sent += 1
        return
    if result.outcome is Outcome.GONE:
        report.gone.add(device.id)
        return
    device.last_failure_at, device.failures = now, min(device.failures + 1, 32_000)
    if result.outcome is Outcome.RETRY and delivery.attempts < MAX_ATTEMPTS:
        delivery.last_error = result.detail
        delivery.next_attempt_at = now + _backoff(delivery.attempts, result.retry_after)
        report.retried += 1
        return
    _settle(delivery, PushStatus.FAILED, result.detail)
    report.failed += 1
    log.warning("push_failed", detail=result.detail, attempts=delivery.attempts)


def _settle(delivery: PushDelivery, status: PushStatus, reason: str | None) -> None:
    """Закрывает доставку окончательным состоянием."""
    delivery.status = status
    delivery.last_error = reason


def _backoff(attempts: int, retry_after: float | None) -> timedelta:
    """Пауза перед следующей попыткой; просьба службы важнее своего расписания."""
    own = timedelta(seconds=BACKOFF_BASE_SECONDS * 4 ** max(attempts - 1, 0))
    asked = timedelta(seconds=retry_after) if retry_after else timedelta(0)
    return min(max(own, asked), BACKOFF_CAP)


async def _sent_last_hour(session: AsyncSession, devices: set[UUID]) -> dict[UUID, int]:
    """Сколько push каждое устройство уже получило за последний час."""
    if not devices:
        return {}
    rows = await session.execute(
        select(PushDelivery.subscription_id, func.count())
        .where(
            PushDelivery.subscription_id.in_(devices),
            PushDelivery.status == PushStatus.SENT,
            PushDelivery.sent_at > func.now() - timedelta(hours=1),
        )
        .group_by(PushDelivery.subscription_id),
    )
    return dict(rows.tuples().all())


async def drain(session: AsyncSession, *, rounds: int = 10) -> Report:
    """Проходы до опустошения созревшей очереди, но не больше `rounds`."""
    total = Report()
    async with new_client() as client:
        for _ in range(rounds):
            report = await run(session, client)
            for name, value in report.as_dict().items():
                setattr(total, name, getattr(total, name) + value)
            if report.claimed < BATCH:
                break
    if total.failed or total.devices_removed:
        log.info("push_drained", **total.as_dict())
    return total
