"""Подписка на еженедельное письмо."""

from datetime import datetime

from sqlalchemy import Boolean, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.shared.enums import Locale


class Subscriber(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Адрес подписчика с двойным подтверждением и токеном отписки."""

    __tablename__ = "newsletter_subscribers"
    __table_args__ = (
        # Живые подписчики: рассылка ходит только по ним, а неподтверждённые и
        # отписавшиеся адреса остаются в таблице навсегда.
        Index(
            "ix_newsletter_active",
            "created_at",
            postgresql_where=text("is_confirmed AND unsubscribed_at IS NULL"),
        ),
    )

    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    locale: Mapped[Locale] = mapped_column(default=Locale.RU)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(default=None)
    unsubscribed_at: Mapped[datetime | None] = mapped_column(default=None)
    unsubscribe_token: Mapped[str] = mapped_column(String(64), unique=True)
    # Отдельный токен подтверждения. Прежде подтверждение и отписка ходили по
    # одному и тому же значению: ссылка «отписаться» из письма подтверждала бы
    # адрес, если её открыть на другом маршруте. Токен гасится при первом
    # использовании.
    confirm_token: Mapped[str | None] = mapped_column(String(64), unique=True, default=None)
    source: Mapped[str | None] = mapped_column(String(64), default=None)
