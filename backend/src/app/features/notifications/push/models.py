"""Подписки устройств на push и журнал доставок."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, Index, Integer, SmallInteger, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.shared.enums import PushStatus


class PushSubscription(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Одно устройство (точнее, один браузер), согласившееся принимать push.

    Адрес подписки — постоянный идентификатор браузера читателя, а секрет
    `auth` участвует в шифровании каждого сообщения. Поэтому в базе они
    лежат запечатанными (`app.core.secrets`), а для поиска и уникальности
    хранится только отпечаток адреса. Утечка дампа не отдаёт ни одного
    адреса.
    """

    __tablename__ = "push_subscriptions"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # SHA-256 адреса подписки, hex. Один адрес — одна строка: повторная
    # подписка того же браузера обновляет её, а не заводит вторую, иначе
    # каждое событие приходило бы на устройство дважды.
    endpoint_hash: Mapped[str] = mapped_column(String(64), unique=True)
    # Запечатанный JSON: адрес, `p256dh` и `auth`.
    sealed: Mapped[str] = mapped_column(Text)
    # Подпись для списка устройств: «Chrome · Android». Сам User-Agent не
    # хранится — он нужен только чтобы читатель узнал своё устройство.
    device_label: Mapped[str] = mapped_column(String(80))
    # Версия сессий читателя на момент подписки. «Завершить все сеансы» и
    # смена пароля двигают её, и устройство, подписанное до этого, больше не
    # получает ничего: брошенный в библиотеке браузер не должен продолжать
    # показывать на экране блокировки чужие ответы.
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_success_at: Mapped[datetime | None] = mapped_column(default=None)
    last_failure_at: Mapped[datetime | None] = mapped_column(default=None)
    # Отказы подряд. Сбрасывается первой удачной доставкой.
    failures: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")


class PushDelivery(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Доставка одного уведомления на одно устройство — исходящая очередь.

    Строка появляется в той же транзакции, что и само уведомление: событие,
    записанное в базу, уже не потеряет свой push, даже если брокер задач в
    этот момент недоступен, — его подберёт обход очереди.
    """

    __tablename__ = "push_deliveries"
    __table_args__ = (
        # Защита от дубля на уровне схемы: повторная постановка, гонка двух
        # воркеров и повторная доставка задачи дают одну строку, а значит —
        # не больше одного сообщения на устройство.
        Index("uq_push_deliveries_once", "notification_id", "subscription_id", unique=True),
        # Очередь: только ждущие, по времени следующей попытки.
        Index(
            "ix_push_deliveries_due",
            "next_attempt_at",
            postgresql_where=text("status = 'pending'"),
        ),
        # Часовой предел устройства считается по отправленным.
        Index("ix_push_deliveries_sent", "subscription_id", "sent_at"),
    )

    notification_id: Mapped[UUID] = mapped_column(
        ForeignKey("notifications.id", ondelete="CASCADE"),
        index=True,
    )
    subscription_id: Mapped[UUID] = mapped_column(
        ForeignKey("push_subscriptions.id", ondelete="CASCADE"),
    )
    status: Mapped[PushStatus] = mapped_column(default=PushStatus.PENDING)
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    sent_at: Mapped[datetime | None] = mapped_column(default=None)
    # Причина без персональных данных: код ответа службы или класс ошибки.
    last_error: Mapped[str | None] = mapped_column(String(120), default=None)
