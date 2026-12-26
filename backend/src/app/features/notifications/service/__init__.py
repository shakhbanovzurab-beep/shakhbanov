"""Уведомления кабинета: лента, счётчик и создание событий.

Сервис собран из частей, у каждой свой модуль: лента (`feed`), отметки и
уборка (`marks`), счётчик непрочитанного (`base`). Создание уведомления —
здесь: его вызывают другие слайсы.
"""

from datetime import timedelta
from typing import Final
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.logging import get_logger
from app.features.notifications.excerpt import excerpt_of
from app.features.notifications.models import Notification
from app.features.notifications.push import outbox
from app.features.notifications.service.broadcast import NotificationBroadcast
from app.features.notifications.service.feed import NotificationFeed
from app.features.notifications.service.marks import NotificationMarks
from app.shared.enums import NotificationKind

log = get_logger(__name__)

# Сколько времени живёт прочитанное уведомление. Непрочитанное не трогается
# никогда: оно ждёт читателя, сколько бы тот ни отсутствовал. Прочитанное —
# это уже история, и хранить её вечно значит платить за таблицу, в которую
# никто не смотрит.
READ_RETENTION: Final = timedelta(days=90)


class NotificationService(NotificationFeed, NotificationMarks, NotificationBroadcast):
    """Лента уведомлений, отметки о прочтении, создание событий и рассылка."""

    async def notify(
        self,
        user_id: UUID,
        kind: NotificationKind,
        *,
        actor_id: UUID | None = None,
        post_id: UUID | None = None,
        comment_id: UUID | None = None,
        payload: dict[str, object] | None = None,
        dedupe_key: str | None = None,
    ) -> bool:
        """Создаёт уведомление; вызывается из других слайсов.

        Вставка идемпотентна по `dedupe_key`: повторная доставка события из
        очереди, двойное нажатие и гонка двух запросов дают одну строку, а не
        три. Возвращает False, когда такое уведомление уже было, — вызывающему
        это нужно, чтобы не отправить второе письмо об одном и том же.
        """
        stmt = pg_insert(Notification).values(
            user_id=user_id,
            kind=kind,
            actor_id=actor_id,
            post_id=post_id,
            comment_id=comment_id,
            payload=payload,
            dedupe_key=dedupe_key,
        )
        if dedupe_key is not None:
            stmt = stmt.on_conflict_do_nothing(
                index_elements=[Notification.user_id, Notification.dedupe_key],
                index_where=Notification.dedupe_key.is_not(None),
            )
        created = (
            await self._session.execute(stmt.returning(Notification.id))
        ).scalar_one_or_none()
        # Push ставится в очередь в той же транзакции: записанное событие уже
        # не потеряет свою доставку, что бы ни случилось с брокером задач.
        queued = await outbox.queue(self._session, [created], kind) if created else 0
        await self._session.commit()
        if created is None:
            return False
        await self._announce(user_id)
        if queued:
            await outbox.kick()
        return True


__all__ = ["READ_RETENTION", "NotificationService", "excerpt_of"]
