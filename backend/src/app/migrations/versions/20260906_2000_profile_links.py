"""Ссылки профиля на внешние площадки.

Словарь, а не столбец на площадку: набор площадок меняется чаще, чем схема
таблицы, а искать по ним не нужно ни одному запросу. Значение по умолчанию —
пустой объект, чтобы существующие аккаунты не читались как `NULL` и код не
разбирал два вида «ссылок нет».

Revision ID: 0024_profile_links
Revises: 0023_drop_magic_links
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0024_profile_links"
down_revision: str | Sequence[str] | None = "0023_drop_magic_links"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"


def upgrade() -> None:
    """Добавляет столбец со ссылками."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.add_column(
        "users",
        sa.Column(
            "links",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="{}",
        ),
    )


def downgrade() -> None:
    """Снимает столбец вместе с содержимым."""
    op.drop_column("users", "links")
