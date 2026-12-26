"""Журнал согласий на рассылку и очередь доставок дайджеста."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import Boolean, ForeignKey, Index, SmallInteger, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from app.features.users.models import User


class ConsentSource(StrEnum):
    """Где читатель дал или отозвал согласие на информационные письма."""

    # Галочка формы входа и регистрации.
    SIGNUP = "signup"
    # Тумблер «Дайджест на почту» в кабинете.
    SETTINGS = "settings"
    # Ссылка «отписаться» из письма.
    UNSUBSCRIBE_LINK = "unsubscribe_link"
    # Приведение прежних данных миграцией 0043: согласия до журнала.
    MIGRATION = "migration"


class DigestStatus(StrEnum):
    """Судьба одного выпуска дайджеста для одного читателя."""

    PENDING = "pending"
    # Захвачено воркером и отправляется. Строка, застрявшая в этом состоянии
    # дольше аренды, закрывается отказом, а не отправляется снова: письмо
    # могло уйти, и второй экземпляр хуже потерянного.
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    # Не отправлялось намеренно: согласие отозвано, писать не о чем, устарело.
    SKIPPED = "skipped"


class ConsentEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Одно изменение согласия на информационные письма — только дописывается.

    Текущее состояние лежит в `users` (`marketing_consent_at`,
    `marketing_withdrawn_at`) и отвечает на вопрос «можно ли писать сейчас».
    Журнал отвечает на другой: когда, откуда и с какого адреса согласие было
    дано и отозвано. Документ согласия обещает хранить время подписки и
    отписки, а перезаписываемая отметка помнит только последнее.
    """

    __tablename__ = "mailing_consent_events"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    granted: Mapped[bool] = mapped_column(Boolean)
    source: Mapped[ConsentSource] = mapped_column(str_enum(ConsentSource))
    ip: Mapped[str | None] = mapped_column(String(45), default=None)

    # Связь нужна для записи, а не для чтения: согласие фиксируется в той же
    # транзакции, что и регистрация, когда у аккаунта ещё нет `id`.
    user: Mapped[User] = relationship()


class DigestDelivery(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Выпуск дайджеста одному читателю — исходящая очередь и журнал итогов.

    Строку заводит планировщик, когда у читателя наступил его час, а
    отправляет воркер. Между ними — база, а не память процесса: перезапуск
    воркера не теряет выпуск и не повторяет его.
    """

    __tablename__ = "digest_deliveries"
    __table_args__ = (
        # Один выпуск на читателя в неделю его календаря — на уровне схемы.
        # Повторный запуск планировщика, два воркера и смена часа в
        # настройках внутри недели дают одну строку, а значит одно письмо.
        Index("uq_digest_deliveries_once", "user_id", "issue", unique=True),
        # Очередь: только ждущие и захваченные, по времени следующего шага.
        Index(
            "ix_digest_deliveries_due",
            "next_attempt_at",
            postgresql_where=text("status IN ('pending', 'sending')"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Неделя по ISO в поясе читателя: «2026-W42».
    issue: Mapped[str] = mapped_column(String(8))
    # Момент, на который приходился час читателя, в UTC.
    scheduled_for: Mapped[datetime]
    status: Mapped[DigestStatus] = mapped_column(
        str_enum(DigestStatus),
        default=DigestStatus.PENDING,
    )
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    sent_at: Mapped[datetime | None] = mapped_column(default=None)
    # Сколько материалов ушло в письме — для разбора «почему пусто».
    entries: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    # Причина без персональных данных: код ответа SMTP или класс ошибки.
    last_error: Mapped[str | None] = mapped_column(String(120), default=None)
