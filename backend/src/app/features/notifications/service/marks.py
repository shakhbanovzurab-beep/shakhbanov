"""Уведомления: отметки о прочтении, удаление и уборка прочитанного."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, update

from app.core.db import affected_rows
from app.features.notifications.models import Notification
from app.features.notifications.schemas import UnreadCount
from app.features.notifications.service.base import NotificationServiceBase


class NotificationMarks(NotificationServiceBase):
    """Отметки, удаление и уборка; каждое изменение рассылает новый счётчик."""

    async def mark_read(self, user_id: UUID, ids: list[UUID]) -> UnreadCount:
        """Отмечает прочитанными указанные уведомления читателя.

        Предикат по владельцу обязателен: без него идентификатор из чужой
        ленты гасил бы чужое уведомление. Чужой идентификатор здесь просто ни
        во что не попадает — отдельного отказа не нужно, а перебором по ответу
        ничего не узнать.
        """
        if ids:
            await self._session.execute(
                update(Notification)
                .where(
                    Notification.user_id == user_id,
                    Notification.id.in_(ids),
                    Notification.read_at.is_(None),
                )
                .values(read_at=datetime.now(UTC)),
            )
            await self._session.commit()
        return await self._announce(user_id)

    async def mark_all_read(self, user_id: UUID) -> UnreadCount:
        """Гасит бейдж целиком."""
        await self._session.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
            .values(read_at=datetime.now(UTC)),
        )
        await self._session.commit()
        return await self._announce(user_id)

    async def remove(self, user_id: UUID, ids: list[UUID]) -> UnreadCount:
        """Удаляет уведомления читателя. Идемпотентно."""
        if ids:
            await self._session.execute(
                delete(Notification).where(
                    Notification.user_id == user_id,
                    Notification.id.in_(ids),
                ),
            )
            await self._session.commit()
        return await self._announce(user_id)

    async def clear_read(self, user_id: UUID) -> None:
        """Убирает всё прочитанное разом."""
        await self._session.execute(
            delete(Notification).where(
                Notification.user_id == user_id,
                Notification.read_at.is_not(None),
            ),
        )
        await self._session.commit()

    async def purge_read(self, before: datetime) -> int:
        """Убирает прочитанные уведомления старше срока.

        Непрочитанные не трогаются никогда: они ждут читателя, сколько бы тот
        ни отсутствовал, и «уведомление, которое исчезло, пока я был в
        отпуске» — это ровно то, ради чего кабинет и заводят.
        """
        result = await self._session.execute(
            delete(Notification).where(
                Notification.read_at.is_not(None),
                Notification.read_at < before,
            ),
        )
        await self._session.commit()
        return affected_rows(result)
