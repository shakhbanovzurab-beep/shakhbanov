"""Точка возврата к чтению.

Блок «Продолжить чтение» знал, сколько осталось, но не знал, где читатель
остановился: ссылка вела на самый верх статьи, и продолжение начиналось с
поиска глазами того абзаца, на котором вкладку закрыли.

Хранится якорь заголовка, а не пиксели и не доля прокрутки: разметка
перевёрстывается на каждой ширине экрана, картинки догружаются и сдвигают
текст, а раздел остаётся тем же. `NULL` — читатель не дошёл ни до одного
заголовка, и материал открывается сверху, как раньше.

Revision ID: 0028_reading_anchor
Revises: 0027_translation_slug
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028_reading_anchor"
down_revision: str | Sequence[str] | None = "0027_translation_slug"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"


def upgrade() -> None:
    """Добавляет якорь раздела к прогрессу чтения."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.add_column("reading_progress", sa.Column("anchor", sa.String(length=120), nullable=True))


def downgrade() -> None:
    """Убирает якорь раздела."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.drop_column("reading_progress", "anchor")
