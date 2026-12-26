"""Схемы публичного API платежей: формы, статус платежа, витрина, кабинет.

Суммы в ответах — целые копейки, как в книге и у банка. Пожертвование
читатель вводит в рублях, поэтому вход формы — целые рубли.
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from app.features.payments.enums import PaymentKind, PaymentStatus, ProductKind

Comment = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Slug = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class PaymentsConfig(BaseModel):
    """Что форме нужно знать до первого нажатия."""

    enabled: bool
    demo: bool
    donation_min_rub: int
    donation_max_rub: int
    presets_rub: list[int]
    # Касса подключена — без почты чек не отправить, поле становится обязательным.
    email_required: bool


class DonationIn(BaseModel):
    """Форма «Поддержать проект»."""

    amount_rub: int = Field(gt=0)
    email: EmailStr | None = None
    comment: Comment | None = None


class PurchaseIn(BaseModel):
    """Кнопка «Купить» в конце статьи."""

    product_id: UUID
    post_slug: Slug | None = None


class CheckoutOut(BaseModel):
    """Платёж заведён: куда отправить читателя."""

    payment_id: UUID
    status: PaymentStatus
    payment_url: str | None


class ProductRef(BaseModel):
    """Товар в статусе платежа и в кабинете."""

    id: UUID
    slug: str
    title: str


class PaymentStatusOut(BaseModel):
    """Страница результата: что стало с платежом.

    Без почты, комментария и данных банка — номер платежа знает тот, кто
    его начал, но ссылка могла уйти дальше (в историю браузера, в пересылку).
    """

    id: UUID
    kind: PaymentKind
    status: PaymentStatus
    amount: int
    created_at: datetime
    product: ProductRef | None
    # Право скачать — только владельцу покупки и только после оплаты.
    purchase_id: UUID | None


class ProductCard(BaseModel):
    """Карточка товара в конце статьи."""

    id: UUID
    slug: str
    kind: ProductKind
    title: str
    summary: str
    price: int
    file_name: str | None
    file_size: int | None


class OwnedOut(BaseModel):
    """Какие из показанных товаров у читателя уже есть."""

    product_ids: list[UUID]


class PurchaseOut(BaseModel):
    """Покупка в кабинете."""

    id: UUID
    product: ProductCard
    amount: int
    paid_at: datetime | None
    revoked: bool
    download_count: int


class HistoryItem(BaseModel):
    """Строка истории платежей в кабинете: и пожертвования, и покупки."""

    id: UUID
    kind: PaymentKind
    status: PaymentStatus
    amount: int
    refunded_amount: int
    description: str
    created_at: datetime
    paid_at: datetime | None
