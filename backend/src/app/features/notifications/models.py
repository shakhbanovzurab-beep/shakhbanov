"""Уведомления в личном кабинете."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.shared.enums import NotificationKind


class Notification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Событие, о котором стоит сказать читателю."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_unread", "user_id", "read_at", "created_at"),
        # Лента кабинета читается курсором по (created_at, id) — порядок
        # столбцов повторяет сортировку выдачи, поэтому строки приходят уже
        # упорядоченными и сортировать нечего.
        Index(
            "ix_notifications_user_feed",
            "user_id",
            text("created_at DESC"),
            text("id DESC"),
        ),
        # Непрочитанные: их считает бейдж на каждой странице сайта, а растёт
        # индекс вместе с очередью непрочитанного, а не со всей историей.
        Index(
            "ix_notifications_unread_only",
            "user_id",
            postgresql_where=text("read_at IS NULL"),
        ),
        # Ключ разового события. Уникальность здесь — это идемпотентность:
        # повторный голос за тот же комментарий, повторная доставка события из
        # очереди и одновременные запросы дают одну строку, а не три.
        Index(
            "uq_notifications_dedupe",
            "user_id",
            "dedupe_key",
            unique=True,
            postgresql_where=text("dedupe_key IS NOT NULL"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[NotificationKind] = mapped_column()
    actor_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )
    post_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"),
        default=None,
        index=True,
    )
    # Ссылка на реплику каскадная намеренно: уведомление ведёт **к** ней, и
    # пережить её оно не может — читатель нажал бы на строку и попал в пустоту.
    # Удалённая реплика уносит с собой и строку ленты, и единицу счётчика.
    comment_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("comments.id", ondelete="CASCADE"),
        default=None,
        index=True,
    )
    # Что именно произошло: выдержка из ответа, имя действующего лица на
    # момент события, якорь на реплику. Снимок нужен потому, что источник
    # переживает уведомление не всегда: комментарий удаляют, аккаунт уходит, а
    # строка ленты обязана оставаться читаемой и после этого.
    payload: Mapped[dict[str, object] | None] = mapped_column(JSONB, default=None)
    # Ключ разового события: `reply:<id>`, `like:<comment>:<actor>`. NULL у
    # тех уведомлений, которые по смыслу могут повторяться.
    dedupe_key: Mapped[str | None] = mapped_column(String(120), default=None)
    read_at: Mapped[datetime | None] = mapped_column(default=None)
