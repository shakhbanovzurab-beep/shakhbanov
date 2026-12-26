"""Английские имя и подпись автора.

Карточка автора под статьёй — единственное место, где имя и подпись читателю
видны рядом с текстом. На английской версии материала они оставались
русскими: поля `display_name` и `bio` одно на все языки.

Столбцами, а не таблицей переводов: полей ровно два, и связь с языком ради них
удорожила бы чтение каждой страницы. `NULL` означает, что перевода нет и
показывается основное значение, — тот же принцип, по которому локаль включают
только при наличии содержимого.

Revision ID: 0026_author_locale
Revises: 0025_projects
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026_author_locale"
down_revision: str | Sequence[str] | None = "0025_projects"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"


def upgrade() -> None:
    """Добавляет английские варианты имени и подписи."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.add_column("users", sa.Column("display_name_en", sa.String(length=120), nullable=True))
    op.add_column("users", sa.Column("bio_en", sa.Text(), nullable=True))


def downgrade() -> None:
    """Убирает английские варианты."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.drop_column("users", "bio_en")
    op.drop_column("users", "display_name_en")
