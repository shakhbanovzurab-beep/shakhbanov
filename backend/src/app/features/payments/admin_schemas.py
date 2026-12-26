"""Схемы админки: товары, их привязка к статьям, журнал платежей, сводка."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.features.payments.enums import EventSource, PaymentKind, PaymentStatus, ProductKind

ProductSlug = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=120),
]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Summary = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
PostSlug = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# Потолок цены — защита от лишнего нуля, а не политика: миллион рублей.
_MAX_PRICE = 100_000_000


class ProductWrite(BaseModel):
    """Новый товар. Цена — в копейках."""

    slug: ProductSlug
    kind: ProductKind
    title_ru: Title
    title_en: Title | None = None
    summary_ru: Summary
    summary_en: Summary | None = None
    price: int = Field(gt=0, le=_MAX_PRICE)
    is_active: bool = False


class ProductUpdate(BaseModel):
    """Правка товара: только присланные поля."""

    slug: ProductSlug | None = None
    kind: ProductKind | None = None
    title_ru: Title | None = None
    title_en: Title | None = None
    summary_ru: Summary | None = None
    summary_en: Summary | None = None
    price: int | None = Field(default=None, gt=0, le=_MAX_PRICE)
    is_active: bool | None = None


class PostLink(BaseModel):
    """Статья, в конце которой показан товар."""

    id: UUID
    slug: str
    title: str


class ProductAdmin(BaseModel):
    """Товар в админке: все поля, статьи и продажи."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    slug: str
    kind: ProductKind
    title_ru: str
    title_en: str | None
    summary_ru: str
    summary_en: str | None
    price: int
    is_active: bool
    file_name: str | None
    file_size: int | None
    file_sha256: str | None
    created_at: datetime
    updated_at: datetime
    posts: list[PostLink] = []
    sold: int = 0


class ProductPostsIn(BaseModel):
    """Набор статей товара целиком: порядок списка — порядок показа."""

    post_slugs: list[PostSlug] = Field(max_length=50)


class PaymentRow(BaseModel):
    """Строка журнала платежей."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: PaymentKind
    status: PaymentStatus
    amount: int
    refunded_amount: int
    description: str
    email: str | None
    provider_payment_id: str | None
    provider_status: str | None
    error_code: str | None
    created_at: datetime
    paid_at: datetime | None


class PaymentPage(BaseModel):
    """Страница журнала."""

    items: list[PaymentRow]
    total: int
    page: int
    pages: int


class EventRow(BaseModel):
    """Сведение о платеже из журнала событий."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    source: EventSource
    provider_status: str | None
    amount: int | None
    success: bool | None
    error_code: str | None
    applied: bool
    note: str | None


class PaymentDetail(PaymentRow):
    """Платёж целиком: комментарий читателя, товар и все сведения банка."""

    comment: str | None
    product_id: UUID | None
    user_id: UUID | None
    error_message: str | None
    expires_at: datetime | None
    refunded_at: datetime | None
    events: list[EventRow]


class RefundIn(BaseModel):
    """Возврат: сумма в копейках; пусто — весь остаток."""

    amount: int | None = Field(default=None, gt=0)


class SummaryRow(BaseModel):
    """Итог по одному виду платежей — пожертвования и покупки раздельно."""

    kind: PaymentKind
    paid_count: int
    gross: int
    refunded: int
    net: int
    open_count: int
    failed_count: int


class MonthRow(BaseModel):
    """Помесячный итог по виду платежа."""

    month: str
    kind: PaymentKind
    paid_count: int
    net: int


class PaymentSummary(BaseModel):
    """Финансовая сводка: виды платежей не смешиваются ни в одной строке."""

    totals: list[SummaryRow]
    months: list[MonthRow]
