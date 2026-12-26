"""Книга платежей: платёж и журнал всего, что о нём стало известно."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from app.features.payments.enums import EventSource, PaymentKind, PaymentStatus
from app.shared.enums import Locale

# Незакрытые состояния: по ним работает сверка с банком. Строка здесь и в
# частичном индексе ниже одна и та же — менять их вместе.
OPEN_STATUSES = (PaymentStatus.CREATED, PaymentStatus.PENDING, PaymentStatus.AUTHORIZED)
_OPEN_SQL = "status IN ('created', 'pending', 'authorized')"


class Payment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Один платёж: пожертвование или покупка.

    `id` уходит в банк как `OrderId`: он случаен, не раскрывает ни числа
    заказов, ни их порядка, и по нему же читатель смотрит судьбу платежа на
    странице результата.

    Суммы — целые копейки. Банк считает в копейках, и любое преобразование
    через `float` на границе давало бы расхождение в сверке суммы
    уведомления — то есть отказ выдать оплаченный товар.
    """

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint(
            "refunded_amount >= 0 AND refunded_amount <= amount",
            name="refund_within_amount",
        ),
        # Терминал Т-Банка принимает только рубли; валюта записана явно, чтобы
        # сводка не складывала разные деньги, если это когда-нибудь изменится.
        CheckConstraint("currency = 'RUB'", name="currency_rub"),
        # Покупка без товара и пожертвование с товаром — ошибка кода, и база
        # её не пропустит, а не только сервис.
        CheckConstraint(
            "(kind = 'purchase') = (product_id IS NOT NULL)",
            name="purchase_has_product",
        ),
        Index(
            "uq_payments_provider_payment_id",
            "provider_payment_id",
            unique=True,
            postgresql_where=text("provider_payment_id IS NOT NULL"),
        ),
        # Повтор того же запроса формы (двойной клик, повтор после обрыва сети)
        # находит уже заведённый платёж, а не создаёт второй.
        Index(
            "uq_payments_idempotency_key",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_payments_open", "updated_at", postgresql_where=text(_OPEN_SQL)),
        Index("ix_payments_kind_status", "kind", "status", "paid_at"),
    )

    kind: Mapped[PaymentKind] = mapped_column(str_enum(PaymentKind))
    status: Mapped[PaymentStatus] = mapped_column(
        str_enum(PaymentStatus),
        default=PaymentStatus.CREATED,
    )
    amount: Mapped[int] = mapped_column(BigInteger)
    refunded_amount: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    currency: Mapped[str] = mapped_column(String(3), default="RUB", server_default="RUB")
    description: Mapped[str] = mapped_column(String(140))
    locale: Mapped[Locale] = mapped_column(default=Locale.RU)

    # Кто платит. Аккаунт необязателен для пожертвования; при удалении
    # аккаунта строка остаётся без связи — платёж это бухгалтерский факт.
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )
    # Почта для чека и письма со ссылкой. Не обязательна для пожертвования.
    email: Mapped[str | None] = mapped_column(String(320), default=None)
    # Слова поддержки от читателя: видит только администратор.
    comment: Mapped[str | None] = mapped_column(Text, default=None)
    product_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"),
        default=None,
        index=True,
    )
    # Статья, из которой пришла покупка: статистика продаж по статьям.
    post_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("posts.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )

    idempotency_key: Mapped[str | None] = mapped_column(String(80), default=None)
    provider_payment_id: Mapped[str | None] = mapped_column(String(32), default=None)
    provider_status: Mapped[str | None] = mapped_column(String(32), default=None)
    payment_url: Mapped[str | None] = mapped_column(String(1024), default=None)
    error_code: Mapped[str | None] = mapped_column(String(32), default=None)
    error_message: Mapped[str | None] = mapped_column(String(255), default=None)

    # До какого момента действует ссылка на форму оплаты.
    expires_at: Mapped[datetime | None] = mapped_column(default=None)
    paid_at: Mapped[datetime | None] = mapped_column(default=None)
    refunded_at: Mapped[datetime | None] = mapped_column(default=None)

    @property
    def order_id(self) -> str:
        """Номер заказа для банка."""
        return str(self.id)


class PaymentEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Сведение о платеже: уведомление, опрос, ответ на создание или возврат.

    Журнал только дописывается. Он отвечает на вопрос «почему платёж в этом
    состоянии» — при споре с покупателем, банком или собственной памятью.
    Данные карты сюда не попадают: банк присылает маску номера, но и её
    хранить незачем (`tbank/notifications.py`).
    """

    __tablename__ = "payment_events"
    __table_args__ = (
        # Банк повторяет одно и то же уведомление, пока не услышит «OK», —
        # иногда часами. Отпечаток тела делает повтор одной строкой журнала.
        Index("uq_payment_events_fingerprint", "payment_id", "fingerprint", unique=True),
    )

    payment_id: Mapped[UUID] = mapped_column(
        ForeignKey("payments.id", ondelete="CASCADE"),
        index=True,
    )
    source: Mapped[EventSource] = mapped_column(str_enum(EventSource))
    provider_status: Mapped[str | None] = mapped_column(String(32), default=None)
    amount: Mapped[int | None] = mapped_column(BigInteger, default=None)
    success: Mapped[bool | None] = mapped_column(Boolean, default=None)
    error_code: Mapped[str | None] = mapped_column(String(32), default=None)
    # Изменило ли сведение состояние платежа. Ложь — повтор, запоздавшее или
    # отвергнутое (несовпадение суммы) сведение.
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str | None] = mapped_column(String(160), default=None)
    fingerprint: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)
