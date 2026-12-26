"""Убирает таблицу одноразовых ссылок входа.

Ссылка исчезла из письма: письмо входа несёт только код. Выдавать её стало
некому, принимать — нечего, и таблица осталась бы хранилищем чужих ключей,
которые никто не гасит.

Откат восстанавливает таблицу пустой. Это честно: выданные ссылки жили
пятнадцать минут, и к моменту отката ни одна из них уже не действует.

Revision ID: 0023_drop_magic_links
Revises: 0022_two_factor_oauth
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023_drop_magic_links"
down_revision: str | Sequence[str] | None = "0022_two_factor_oauth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"


def upgrade() -> None:
    """Снимает индексы и саму таблицу."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.drop_index("ix_magic_links_user_active", table_name="magic_links")
    op.drop_index(op.f("ix_magic_links_jti"), table_name="magic_links")
    op.drop_index(op.f("ix_magic_links_created_at"), table_name="magic_links")
    op.drop_table("magic_links")


def downgrade() -> None:
    """Возвращает таблицу — пустой, как её создавала миграция 0009."""
    op.create_table(
        "magic_links",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("jti", sa.String(length=36), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_magic_links_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_magic_links")),
    )
    op.create_index(op.f("ix_magic_links_created_at"), "magic_links", ["created_at"])
    op.create_index(op.f("ix_magic_links_jti"), "magic_links", ["jti"], unique=True)
    op.create_index("ix_magic_links_user_active", "magic_links", ["user_id", "used_at"])
