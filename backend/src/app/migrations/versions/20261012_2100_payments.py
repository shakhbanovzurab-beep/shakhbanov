"""Платежи через интернет-эквайринг Т-Банка: пожертвования и цифровые материалы.

`products` — витрина цифровых материалов: цена в копейках, ключ файла в
закрытой корзине хранилища, выключатель витрины.

`product_posts` — в конце каких статей показан товар.

`payments` — книга платежей обоих видов. `kind` разделяет пожертвование и
покупку на уровне строки: у них разная бизнес-логика и разные строки
финансовой сводки. Проверки схемы не пропускают покупку без товара,
неположительную сумму, возврат больше суммы и валюту кроме рубля.

`payment_events` — журнал всего, что о платеже стало известно: ответ на
создание, уведомления банка, опросы, возвраты. Отпечаток тела уникален в
пределах платежа, поэтому повтор уведомления не плодит строк.

`purchases` — право читателя скачивать материал. Одна строка на платёж
(идемпотентная выдача) и не больше одной действующей на пару «читатель —
товар».

Revision ID: 0044_payments
Revises: 0043_mailing_consents
Create Date: 2026-10-12 21:00

"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0044_payments"
down_revision: str | Sequence[str] | None = "0043_mailing_consents"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"
_OPEN_SQL = "status IN ('created', 'pending', 'authorized')"


def _enum(name: str, *values: str) -> sa.Enum:
    """Перечисление строкой с проверкой — как `str_enum` в моделях."""
    return sa.Enum(*values, name=name, native_enum=False, length=32)


def _stamps() -> list[sa.Column[Any]]:
    """Первичный ключ и метки времени — как у всех таблиц проекта."""
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    """Заводит витрину, книгу платежей, журнал и права доступа."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    _create_products()
    _create_payments()
    _create_events()
    _create_purchases()


def _create_products() -> None:
    kind = _enum("productkind", "source_code", "script", "archive", "template", "dataset", "other")
    op.create_table(
        "products",
        *_stamps(),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("kind", kind, nullable=False),
        sa.Column("title_ru", sa.String(length=200), nullable=False),
        sa.Column("title_en", sa.String(length=200), nullable=True),
        sa.Column("summary_ru", sa.Text(), nullable=False),
        sa.Column("summary_en", sa.Text(), nullable=True),
        sa.Column("price", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="RUB", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("file_key", sa.String(length=512), nullable=True),
        sa.Column("file_name", sa.String(length=255), nullable=True),
        sa.Column("file_size", sa.BigInteger(), nullable=True),
        sa.Column("file_content_type", sa.String(length=127), nullable=True),
        sa.Column("file_sha256", sa.String(length=64), nullable=True),
        sa.CheckConstraint("price > 0", name=op.f("ck_products_price_positive")),
        sa.CheckConstraint("currency = 'RUB'", name=op.f("ck_products_currency_rub")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
        sa.UniqueConstraint("slug", name=op.f("uq_products_slug")),
    )
    op.create_index(op.f("ix_products_created_at"), "products", ["created_at"])
    op.create_table(
        "product_posts",
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.SmallInteger(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_product_posts_product_id_products"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["posts.id"],
            name=op.f("fk_product_posts_post_id_posts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("product_id", "post_id", name=op.f("pk_product_posts")),
    )
    op.create_index(op.f("ix_product_posts_post_id"), "product_posts", ["post_id"])


def _create_payments() -> None:
    op.create_table(
        "payments",
        *_stamps(),
        *_payment_columns(),
        *_payment_constraints(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
    )
    _create_payment_indexes()


def _payment_columns() -> list[sa.Column[Any]]:
    status = _enum(
        "paymentstatus",
        "created",
        "pending",
        "authorized",
        "paid",
        "partially_refunded",
        "refunded",
        "rejected",
        "canceled",
        "failed",
    )
    locale = _enum("locale", "ru", "en")
    return [
        sa.Column("kind", _enum("paymentkind", "donation", "purchase"), nullable=False),
        sa.Column("status", status, nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("refunded_amount", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="RUB", nullable=False),
        sa.Column("description", sa.String(length=140), nullable=False),
        sa.Column("locale", locale, nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("product_id", sa.Uuid(), nullable=True),
        sa.Column("post_id", sa.Uuid(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=80), nullable=True),
        sa.Column("provider_payment_id", sa.String(length=32), nullable=True),
        sa.Column("provider_status", sa.String(length=32), nullable=True),
        sa.Column("payment_url", sa.String(length=1024), nullable=True),
        sa.Column("error_code", sa.String(length=32), nullable=True),
        sa.Column("error_message", sa.String(length=255), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True),
    ]


def _payment_constraints() -> list[sa.Constraint]:
    return [
        sa.CheckConstraint("amount > 0", name=op.f("ck_payments_amount_positive")),
        sa.CheckConstraint(
            "refunded_amount >= 0 AND refunded_amount <= amount",
            name=op.f("ck_payments_refund_within_amount"),
        ),
        sa.CheckConstraint("currency = 'RUB'", name=op.f("ck_payments_currency_rub")),
        sa.CheckConstraint(
            "(kind = 'purchase') = (product_id IS NOT NULL)",
            name=op.f("ck_payments_purchase_has_product"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_payments_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_payments_product_id_products"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["posts.id"],
            name=op.f("fk_payments_post_id_posts"),
            ondelete="SET NULL",
        ),
    ]


def _create_payment_indexes() -> None:
    for column in ("created_at", "user_id", "product_id", "post_id"):
        op.create_index(op.f(f"ix_payments_{column}"), "payments", [column])
    op.create_index(
        "uq_payments_provider_payment_id",
        "payments",
        ["provider_payment_id"],
        unique=True,
        postgresql_where=sa.text("provider_payment_id IS NOT NULL"),
    )
    op.create_index(
        "uq_payments_idempotency_key",
        "payments",
        ["idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "ix_payments_open",
        "payments",
        ["updated_at"],
        postgresql_where=sa.text(_OPEN_SQL),
    )
    op.create_index("ix_payments_kind_status", "payments", ["kind", "status", "paid_at"])


def _create_events() -> None:
    source = _enum("eventsource", "init", "notification", "poll", "refund", "admin")
    op.create_table(
        "payment_events",
        *_stamps(),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("source", source, nullable=False),
        sa.Column("provider_status", sa.String(length=32), nullable=True),
        sa.Column("amount", sa.BigInteger(), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=True),
        sa.Column("error_code", sa.String(length=32), nullable=True),
        sa.Column("applied", sa.Boolean(), nullable=False),
        sa.Column("note", sa.String(length=160), nullable=True),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
            name=op.f("fk_payment_events_payment_id_payments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_events")),
    )
    op.create_index(op.f("ix_payment_events_created_at"), "payment_events", ["created_at"])
    op.create_index(op.f("ix_payment_events_payment_id"), "payment_events", ["payment_id"])
    op.create_index(
        "uq_payment_events_fingerprint",
        "payment_events",
        ["payment_id", "fingerprint"],
        unique=True,
    )


def _create_purchases() -> None:
    op.create_table(
        "purchases",
        *_stamps(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("download_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_download_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_purchases_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_purchases_product_id_products"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
            name=op.f("fk_purchases_payment_id_payments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchases")),
        sa.UniqueConstraint("payment_id", name=op.f("uq_purchases_payment_id")),
    )
    for column in ("created_at", "user_id", "product_id"):
        op.create_index(op.f(f"ix_purchases_{column}"), "purchases", [column])
    op.create_index(
        "uq_purchases_active",
        "purchases",
        ["user_id", "product_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )


def downgrade() -> None:
    """Убирает таблицы в обратном порядке зависимостей."""
    op.drop_table("purchases")
    op.drop_table("payment_events")
    op.drop_table("payments")
    op.drop_table("product_posts")
    op.drop_table("products")
