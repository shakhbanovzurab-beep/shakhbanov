"""Витрина цифровых материалов: товар, его привязка к статьям и право доступа."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from app.features.payments.enums import ProductKind


class Product(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Цифровой материал на продажу: код, скрипт, архив, шаблон, набор данных.

    Файл лежит в закрытой корзине хранилища и не имеет публичного адреса:
    его ключ знает только сервер, а покупатель получает подписанную ссылку на
    минуту (`downloads.py`). Цена — целые копейки, как и платёж.

    Удалить товар, который кто-то купил, нельзя (RESTRICT у покупок): право
    покупателя на скачивание переживает снятие товара с витрины. Для этого
    есть `is_active`.
    """

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("currency = 'RUB'", name="currency_rub"),
    )

    slug: Mapped[str] = mapped_column(String(120), unique=True)
    kind: Mapped[ProductKind] = mapped_column(str_enum(ProductKind))
    title_ru: Mapped[str] = mapped_column(String(200))
    title_en: Mapped[str | None] = mapped_column(String(200), default=None)
    summary_ru: Mapped[str] = mapped_column(Text)
    summary_en: Mapped[str | None] = mapped_column(Text, default=None)
    price: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="RUB", server_default="RUB")
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    file_key: Mapped[str | None] = mapped_column(String(512), default=None)
    file_name: Mapped[str | None] = mapped_column(String(255), default=None)
    file_size: Mapped[int | None] = mapped_column(BigInteger, default=None)
    file_content_type: Mapped[str | None] = mapped_column(String(127), default=None)
    file_sha256: Mapped[str | None] = mapped_column(String(64), default=None)


class ProductPost(Base):
    """Товар показан в конце статьи. Один товар — в нескольких статьях."""

    __tablename__ = "product_posts"

    product_id: Mapped[UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        primary_key=True,
    )
    post_id: Mapped[UUID] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    position: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")


class Purchase(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Право читателя скачивать купленный материал.

    Строка появляется только из подтверждённой оплаты (`fulfillment.py`) и
    ровно одна на платёж — уникальность `payment_id` делает выдачу
    идемпотентной при повторных уведомлениях банка. Полный возврат денег
    отзывает право (`revoked_at`), частичный — нет.
    """

    __tablename__ = "purchases"
    __table_args__ = (
        # Купить то, что уже куплено и не отозвано, нельзя: второй платёж за
        # тот же материал не нужен ни читателю, ни нам.
        Index(
            "uq_purchases_active",
            "user_id",
            "product_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[UUID] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"),
        index=True,
    )
    payment_id: Mapped[UUID] = mapped_column(
        ForeignKey("payments.id", ondelete="RESTRICT"),
        unique=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)
    download_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_download_at: Mapped[datetime | None] = mapped_column(default=None)

    product: Mapped[Product] = relationship(lazy="raise")
