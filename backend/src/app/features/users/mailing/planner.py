"""Планировщик: заводит выпуск дайджеста тем, у кого наступил их час.

Планировщик ничего не отправляет — только пишет строки `digest_deliveries`.
Отправка — дело воркера (`sender`), и разделение здесь ради надёжности:
выпуск, записанный в базу, переживает и сбой почты, и перезапуск воркера, а
уникальность «читатель + неделя» на уровне схемы не даёт завести его дважды,
сколько бы раз и сколькими процессами планировщик ни запускался.
"""

from datetime import datetime
from typing import Any, Final

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import affected_rows
from app.features.users.mailing.consent import may_send_clause
from app.features.users.mailing.models import DigestDelivery
from app.features.users.mailing.schedule import MIN_INTERVAL, due_slot
from app.features.users.models import User, UserSettings

# Сколько строк вставляется одним запросом: предел параметров драйвера
# далеко, но длинный VALUES — это долгая блокировка индекса уникальности.
_INSERT_CHUNK: Final = 500


async def plan(session: AsyncSession, now: datetime) -> int:
    """Заводит выпуски для всех, у кого сейчас их час. Возвращает число новых.

    Отбор по согласию и давности идёт запросом, а час и день — в Python:
    смещение пояса с переходами часов не выразить предикатом честно. Запрос
    читает только пять коротких столбцов и без предела по строкам: прежний
    отбор с `LIMIT` и фильтром после него молча терял читателей, когда
    подписчиков без письма на этой неделе становилось больше предела.
    """
    rows = await session.execute(
        select(
            UserSettings.user_id,
            UserSettings.digest_weekday,
            UserSettings.digest_hour,
            UserSettings.timezone,
            UserSettings.digest_sent_at,
        )
        .join(User, User.id == UserSettings.user_id)
        .where(
            may_send_clause(),
            or_(
                UserSettings.digest_sent_at.is_(None),
                UserSettings.digest_sent_at <= now - MIN_INTERVAL,
            ),
        ),
    )
    planned: list[dict[str, Any]] = []
    for user_id, weekday, hour, timezone, last_sent in rows:
        due = due_slot(
            weekday=weekday,
            hour=hour,
            timezone=timezone,
            last_sent=last_sent,
            now=now,
        )
        if due is not None:
            slot, issue = due
            planned.append(
                {"user_id": user_id, "issue": issue, "scheduled_for": slot, "next_attempt_at": now},
            )

    created = 0
    for start in range(0, len(planned), _INSERT_CHUNK):
        stmt = (
            pg_insert(DigestDelivery)
            .values(planned[start : start + _INSERT_CHUNK])
            .on_conflict_do_nothing(index_elements=[DigestDelivery.user_id, DigestDelivery.issue])
        )
        created += affected_rows(await session.execute(stmt))
    await session.commit()
    return created
