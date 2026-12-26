"""Уборка ленты уведомлений.

Уведомления пишутся на каждый ответ и каждый голос и не удаляются никем: у
активного обсуждения это тысячи строк в неделю на одного автора. Таблица
растёт быстрее любой другой в системе, а читает её только кабинет — и только
верхушку.

Уборка трогает **исключительно прочитанное**. Непрочитанное уведомление ждёт
читателя, сколько бы тот ни отсутствовал: «пришёл из отпуска, а ответов нет»
— это ровно та потеря, ради предотвращения которой кабинет и заводят.
"""

from datetime import UTC, datetime
from uuid import UUID

from app.core.db import session_factory
from app.core.jobs import tracked
from app.core.logging import get_logger
from app.core.tasks import broker
from app.features.notifications.service import READ_RETENTION, NotificationService
from app.features.posts.models import Post

log = get_logger(__name__)


@broker.task(task_name="notifications.purge", schedule=[{"cron": "45 4 * * *"}])
@tracked("notifications.purge")
async def purge_notifications() -> dict[str, object]:
    """Убирает прочитанные уведомления старше срока хранения."""
    cutoff = datetime.now(UTC) - READ_RETENTION
    async with session_factory() as session:
        removed = await NotificationService(session).purge_read(cutoff)
    log.info("notifications_purged", removed=removed, days=READ_RETENTION.days)
    return {"removed": removed}


@broker.task(task_name="notifications.new_post")
@tracked("notifications.new_post")
async def broadcast_new_post(post_id: str) -> dict[str, object]:
    """Рассылает уведомление о вышедшей статье.

    Задача, а не вызов на месте: адресатов — все читатели, и публикация
    редактора не должна ждать, пока их строки запишутся.
    """
    async with session_factory() as session:
        post = await session.get(Post, UUID(post_id))
        created = await NotificationService(session).broadcast_new_post(post) if post else 0
    log.info("new_post_broadcast", post_id=post_id, created=created)
    return {"created": created}
