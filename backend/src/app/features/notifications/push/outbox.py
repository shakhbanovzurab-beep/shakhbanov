"""Постановка push в очередь — в транзакции самого уведомления.

Здесь нет ни сети, ни шифрования: только строки `push_deliveries` по одной на
устройство читателя, которому этот вид уведомлений разрешён. Отправляет их
воркер (`dispatch`), а этот модуль лишь будит его — и то без гарантий:
недоступный брокер не страшен, очередь обойдёт расписание.
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, literal, select, true
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import affected_rows
from app.core.logging import get_logger
from app.features.notifications.models import Notification
from app.features.notifications.push.categories import pushable, setting_of
from app.features.notifications.push.jobs import deliver_due
from app.features.notifications.push.keys import is_enabled
from app.features.notifications.push.models import PushDelivery, PushSubscription
from app.features.users.models import User, UserSettings
from app.shared.enums import NotificationKind, PushStatus

log = get_logger(__name__)


async def queue(
    session: AsyncSession,
    notification_ids: Sequence[UUID],
    kind: NotificationKind,
) -> int:
    """Заводит доставки для свежих уведомлений одного вида. Коммит — за вызывающим.

    Один запрос на любое число уведомлений: рассылка о новой статье ставит
    в очередь всех читателей разом, а не по запросу на каждого. Устройство,
    подписанное до «завершить все сеансы», в очередь не попадает (см.
    `PushSubscription.token_version`).
    """
    if not notification_ids or not is_enabled() or not pushable(kind):
        return 0
    wanted = func.coalesce(setting_of(kind), true())
    rows = (
        select(
            func.gen_random_uuid(),
            Notification.id,
            PushSubscription.id,
            literal(PushStatus.PENDING.value),
        )
        .join(PushSubscription, PushSubscription.user_id == Notification.user_id)
        .join(User, User.id == Notification.user_id)
        .outerjoin(UserSettings, UserSettings.user_id == Notification.user_id)
        .where(
            Notification.id.in_(notification_ids),
            User.is_active,
            PushSubscription.token_version == User.token_version,
            wanted,
        )
    )
    stmt = (
        pg_insert(PushDelivery)
        .from_select(["id", "notification_id", "subscription_id", "status"], rows)
        .on_conflict_do_nothing(
            index_elements=[PushDelivery.notification_id, PushDelivery.subscription_id],
        )
    )
    return affected_rows(await session.execute(stmt))


async def kick() -> None:
    """Будит воркер доставки. Отказ брокера не роняет ничего: очередь в базе."""
    if not is_enabled():
        return
    try:
        await deliver_due.kiq()
    except Exception as exc:  # noqa: BLE001 — брокер не должен ронять событие
        log.warning("push_kick_failed", error=type(exc).__name__)
