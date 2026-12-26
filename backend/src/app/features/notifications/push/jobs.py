"""Звонарь: фоновые задачи доставки push.

Две задачи. `push.deliver` будится каждым новым уведомлением и уносит
очередь сразу — ответ на комментарий приходит на телефон за секунды.
`push.sweep` идёт по расписанию раз в минуту и подбирает то, что первая не
взяла: повторы после отказа службы, доставки, поставленные при недоступном
брокере, и строки, чья аренда истекла вместе с упавшим воркером.

Уборка раз в сутки: журнал доставок нужен для разбора отказов и часового
предела, а не навсегда; устройство, которое неделями только отказывает,
удаляется — служба доставки, по-видимому, забыла его, не сказав об этом.
"""

from datetime import timedelta
from typing import Final

from sqlalchemy import delete, func, or_

from app.core.db import affected_rows, session_factory
from app.core.jobs import tracked
from app.core.logging import get_logger
from app.core.tasks import broker
from app.features.notifications.push.dispatch import drain
from app.features.notifications.push.keys import is_enabled
from app.features.notifications.push.models import PushDelivery, PushSubscription
from app.shared.enums import PushStatus

log = get_logger(__name__)

# Сколько живёт закрытая запись журнала доставок.
JOURNAL_RETENTION: Final = timedelta(days=14)
# Устройство с таким числом отказов подряд и без удачи за этот срок — мёртвое.
DEAD_FAILURES: Final = 10
DEAD_AFTER: Final = timedelta(days=30)


async def _deliver() -> dict[str, object]:
    """Общий ход обеих задач доставки."""
    if not is_enabled():
        return {"skipped": "vapid_not_configured"}
    async with session_factory() as session:
        report = await drain(session)
    return dict(report.as_dict())


@broker.task(task_name="push.deliver")
@tracked("push.deliver")
async def deliver_due() -> dict[str, object]:
    """Отправляет созревшие доставки сразу после события."""
    return await _deliver()


@broker.task(task_name="push.sweep", schedule=[{"cron": "* * * * *"}])
@tracked("push.sweep")
async def sweep_due() -> dict[str, object]:
    """Подбирает повторы и всё, что пропустила задача по событию."""
    return await _deliver()


@broker.task(task_name="push.cleanup", schedule=[{"cron": "55 4 * * *"}])
@tracked("push.cleanup")
async def cleanup() -> dict[str, object]:
    """Убирает старый журнал и устройства, которые только отказывают."""
    async with session_factory() as session:
        journal = await session.execute(
            delete(PushDelivery).where(
                PushDelivery.status != PushStatus.PENDING,
                PushDelivery.created_at < func.now() - JOURNAL_RETENTION,
            ),
        )
        dead = await session.execute(
            delete(PushSubscription).where(
                PushSubscription.failures >= DEAD_FAILURES,
                or_(
                    PushSubscription.last_success_at.is_(None),
                    PushSubscription.last_success_at < func.now() - DEAD_AFTER,
                ),
            ),
        )
        await session.commit()
    result = {"journal": affected_rows(journal), "devices": affected_rows(dead)}
    log.info("push_cleaned", **result)
    return dict(result)
