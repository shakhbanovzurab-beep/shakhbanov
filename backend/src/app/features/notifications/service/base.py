"""Уведомления: сессия запроса и счётчик непрочитанного, который видят открытые вкладки."""

from collections.abc import Collection
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.notifications.models import Notification
from app.features.notifications.realtime import publish_unread
from app.features.notifications.schemas import UnreadCount


class NotificationServiceBase:
    """Сессия и счётчик непрочитанного — общие для ленты, отметок и создания."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def unread_count(self, user_id: UUID) -> int:
        """Сколько уведомлений не прочитано."""
        return (
            await self._session.scalar(
                select(func.count())
                .select_from(Notification)
                .where(Notification.user_id == user_id, Notification.read_at.is_(None)),
            )
        ) or 0

    async def _announce(self, user_id: UUID) -> UnreadCount:
        """Считает непрочитанные и рассылает число открытым вкладкам.

        Одна точка на все изменения счётчика: и создание уведомления, и
        отметка о прочтении, и удаление. Иначе вторая открытая вкладка
        показывала бы своё число до следующего опроса — а опроса, ради
        которого всё и затевалось, больше нет.
        """
        unread = await self.unread_count(user_id)
        await publish_unread(user_id, unread)
        return UnreadCount(unread=unread)

    async def _announce_many(self, user_ids: Collection[UUID]) -> None:
        """То же для рассылки: один запрос на всех адресатов, а не по запросу на каждого."""
        if not user_ids:
            return
        rows = await self._session.execute(
            select(Notification.user_id, func.count())
            .where(Notification.user_id.in_(user_ids), Notification.read_at.is_(None))
            .group_by(Notification.user_id),
        )
        for user_id, unread in rows.tuples():
            await publish_unread(user_id, unread)
