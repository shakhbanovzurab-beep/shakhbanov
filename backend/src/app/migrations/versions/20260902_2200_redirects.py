"""redirects

Карта переезда со старой платформы: произвольный старый путь → новый адрес
или 410. `post_slug_history` эту роль занять не может — она хранит слаг, а не
путь, и цель берёт из `posts.slug`, поэтому про старые адреса вида
`/about-me` или `/2fa` не знает ничего.

Таблица заводится пустой: какие из 134 старых адресов переносить, сливать или
закрывать — решение владельца, а не миграции.

Revision ID: 0013_redirects
Revises: 0012_content_updated_at
Create Date: 2026-09-02 22:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_redirects"
down_revision: str | None = "0012_content_updated_at"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Заводит таблицу правил переезда.

    Старый путь уникален: два правила на один адрес сделали бы редирект
    неоднозначным, а какое из них сработает — зависело бы от порядка строк.
    """
    op.create_table(
        "redirects",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("old_path", sa.String(length=512), nullable=False),
        sa.Column("new_path", sa.String(length=512), nullable=True),
        sa.Column("status", sa.SmallInteger(), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_redirects"),
    )
    op.create_index("ix_redirects_old_path", "redirects", ["old_path"], unique=True)


def downgrade() -> None:
    """Убирает карту переезда целиком."""
    op.drop_table("redirects")
