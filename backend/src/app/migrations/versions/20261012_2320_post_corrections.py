"""Опровержение у языковой версии материала (N-02).

Статья с ошибкой не удаляется: она получает блок над текстом — дата, что было
неверно, что верно — и `correction` в разметке. Опровержение у каждой
языковой версии своё, на её языке, поэтому поля живут в `post_translations`.
Пусто — опровержения нет; у всех существующих материалов так и остаётся.

Revision ID: 0047_post_corrections
Revises: 0046_news_fast_primaries
Create Date: 2026-10-12 23:20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047_post_corrections"
down_revision: str | Sequence[str] | None = "0046_news_fast_primaries"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"
_TABLE = "post_translations"


def upgrade() -> None:
    """Три необязательных поля: добавляются без перезаписи таблицы."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.add_column(_TABLE, sa.Column("correction_on", sa.Date(), nullable=True))
    op.add_column(_TABLE, sa.Column("correction_wrong", sa.Text(), nullable=True))
    op.add_column(_TABLE, sa.Column("correction_right", sa.Text(), nullable=True))


def downgrade() -> None:
    """Убирает поля опровержения."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    for column in ("correction_right", "correction_wrong", "correction_on"):
        op.drop_column(_TABLE, column)
