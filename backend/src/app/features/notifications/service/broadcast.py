"""Уведомления: рассылка о новой статье всем, кто её ждёт."""

from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy import func, literal, select, true
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.features.notifications.models import Notification
from app.features.notifications.push import outbox
from app.features.notifications.service.base import NotificationServiceBase
from app.features.posts.models import Post
from app.features.users.models import User, UserSettings
from app.shared.enums import NotificationKind

# Сколько статья считается новой. Публикация повторяется на каждую правку
# опечатки, а `publish.sh --all` проходит весь каталог: без окна каждая
# правка старой статьи звонила бы читателям, зарегистрированным после её
# выхода. Двое суток — запас на дату в заголовке файла, поставленную
# накануне выпуска.
FRESH_WINDOW: Final = timedelta(hours=48)
# Раздел новостей. Новости выпускает машина до трёх в сутки; звонок о каждой
# превратил бы колокольчик в ленту новостей, а не в сигнал.
NEWS_CATEGORY: Final = "news"


def is_announceable(post: Post, now: datetime | None = None) -> bool:
    """Стоит ли звонить читателям об этом материале."""
    if not post.is_public or post.published_at is None:
        return False
    if post.category is not None and post.category.slug == NEWS_CATEGORY:
        return False
    return post.published_at >= (now or datetime.now(UTC)) - FRESH_WINDOW


class NotificationBroadcast(NotificationServiceBase):
    """Рассылка о новом материале."""

    async def broadcast_new_post(self, post: Post) -> int:
        """Заводит уведомление о статье каждому читателю, который его хочет.

        Один запрос на всех адресатов: `INSERT … SELECT` по таблице
        пользователей. Ключ разового события `post:<id>` делает рассылку
        идемпотентной — повторная публикация той же статьи, повторная
        доставка задачи и гонка двух воркеров не дают второго звонка.

        Автор о своей статье не извещается. Возвращает число новых
        уведомлений.
        """
        if not is_announceable(post):
            return 0
        recipients = (
            select(
                func.gen_random_uuid(),
                User.id,
                literal(NotificationKind.NEW_POST.value),
                literal(post.id),
                literal(post.author_id),
                literal(f"post:{post.id}"),
            )
            .outerjoin(UserSettings, UserSettings.user_id == User.id)
            .where(
                User.is_active,
                User.id != post.author_id,
                func.coalesce(UserSettings.post_notifications, true()),
            )
        )
        stmt = (
            pg_insert(Notification)
            .from_select(
                ["id", "user_id", "kind", "post_id", "actor_id", "dedupe_key"],
                recipients,
            )
            .on_conflict_do_nothing(
                index_elements=[Notification.user_id, Notification.dedupe_key],
                index_where=Notification.dedupe_key.is_not(None),
            )
            .returning(Notification.id, Notification.user_id)
        )
        created = list((await self._session.execute(stmt)).tuples().all())
        ids = [notification_id for notification_id, _ in created]
        queued = await outbox.queue(self._session, ids, NotificationKind.NEW_POST)
        await self._session.commit()
        await self._announce_many({user_id for _, user_id in created})
        if queued:
            await outbox.kick()
        return len(created)
