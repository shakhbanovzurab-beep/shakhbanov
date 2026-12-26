"""Дата содержательной правки материала, отдельная от служебной updated_at.

Revision ID: 0012_content_updated_at
Revises: 0011_post_slug_history
Create Date: 2026-09-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_content_updated_at"
down_revision: str | Sequence[str] | None = "0011_post_slug_history"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Добавляет content_updated_at и заполняет его по существующим данным.

    Для уже опубликованных материалов честное значение — дата публикации:
    правок после неё не было, а `updated_at` у всех записей одинаков и равен
    моменту импорта. Объявлять импорт редакционной правкой нельзя.
    """
    op.add_column(
        "posts",
        sa.Column("content_updated_at", sa.DateTime(timezone=False), nullable=True),
    )
    op.execute("UPDATE posts SET content_updated_at = published_at WHERE published_at IS NOT NULL")


def downgrade() -> None:
    """Убирает столбец."""
    op.drop_column("posts", "content_updated_at")
