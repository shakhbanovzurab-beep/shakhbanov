"""Звонарь: push-уведомления — подписки устройств, очередь доставок, категории.

`push_subscriptions` — по строке на браузер: отпечаток адреса подписки для
поиска и уникальности, запечатанные адрес и ключи, подпись устройства и
версия сессий читателя на момент подписки.

`push_deliveries` — исходящая очередь и журнал: доставка одного уведомления
на одно устройство. Уникальность пары — защита от дубля на уровне схемы.

В `user_settings` — колокольчик о новых статьях и пять категорий push. Все
по умолчанию включены: push всё равно не приходит, пока читатель сам не
подпишет устройство, а колокольчик о новой статье — то, ради чего на блог и
подписываются.

Revision ID: 0041_push_notifications
Revises: 0040_comment_heading_rerender
Create Date: 2026-10-12 13:00

"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0041_push_notifications"
down_revision: str | Sequence[str] | None = "0040_comment_heading_rerender"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"
_STATUS = sa.Enum(
    "pending",
    "sent",
    "failed",
    "skipped",
    name="pushstatus",
    native_enum=False,
    length=32,
)
_SETTINGS = (
    "post_notifications",
    "push_replies",
    "push_reactions",
    "push_posts",
    "push_moderation",
    "push_account",
)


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
    """Заводит подписки, очередь доставок и переключатели категорий."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    for column in _SETTINGS:
        op.add_column(
            "user_settings",
            sa.Column(column, sa.Boolean(), server_default="true", nullable=False),
        )
    _create_subscriptions()
    _create_deliveries()


def _create_subscriptions() -> None:
    """Подписки устройств."""
    op.create_table(
        "push_subscriptions",
        *_stamps(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("endpoint_hash", sa.String(length=64), nullable=False),
        sa.Column("sealed", sa.Text(), nullable=False),
        sa.Column("device_label", sa.String(length=80), nullable=False),
        sa.Column("token_version", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failures", sa.SmallInteger(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_push_subscriptions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_push_subscriptions")),
        sa.UniqueConstraint("endpoint_hash", name=op.f("uq_push_subscriptions_endpoint_hash")),
    )
    op.create_index(
        op.f("ix_push_subscriptions_created_at"),
        "push_subscriptions",
        ["created_at"],
    )
    op.create_index(op.f("ix_push_subscriptions_user_id"), "push_subscriptions", ["user_id"])


def _create_deliveries() -> None:
    """Очередь и журнал доставок."""
    op.create_table(
        "push_deliveries",
        *_stamps(),
        sa.Column("notification_id", sa.Uuid(), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=False),
        sa.Column("status", _STATUS, nullable=False),
        sa.Column("attempts", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=120), nullable=True),
        sa.ForeignKeyConstraint(
            ["notification_id"],
            ["notifications.id"],
            name=op.f("fk_push_deliveries_notification_id_notifications"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["subscription_id"],
            ["push_subscriptions.id"],
            name=op.f("fk_push_deliveries_subscription_id_push_subscriptions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_push_deliveries")),
    )
    op.create_index(op.f("ix_push_deliveries_created_at"), "push_deliveries", ["created_at"])
    op.create_index(
        op.f("ix_push_deliveries_notification_id"),
        "push_deliveries",
        ["notification_id"],
    )
    op.create_index(
        "uq_push_deliveries_once",
        "push_deliveries",
        ["notification_id", "subscription_id"],
        unique=True,
    )
    op.create_index(
        "ix_push_deliveries_due",
        "push_deliveries",
        ["next_attempt_at"],
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index("ix_push_deliveries_sent", "push_deliveries", ["subscription_id", "sent_at"])


def downgrade() -> None:
    """Убирает push целиком: подписки, очередь и переключатели."""
    op.drop_index("ix_push_deliveries_sent", table_name="push_deliveries")
    op.drop_index("ix_push_deliveries_due", table_name="push_deliveries")
    op.drop_index("uq_push_deliveries_once", table_name="push_deliveries")
    op.drop_index(op.f("ix_push_deliveries_notification_id"), table_name="push_deliveries")
    op.drop_index(op.f("ix_push_deliveries_created_at"), table_name="push_deliveries")
    op.drop_table("push_deliveries")
    op.drop_index(op.f("ix_push_subscriptions_user_id"), table_name="push_subscriptions")
    op.drop_index(op.f("ix_push_subscriptions_created_at"), table_name="push_subscriptions")
    op.drop_table("push_subscriptions")
    for column in reversed(_SETTINGS):
        op.drop_column("user_settings", column)
