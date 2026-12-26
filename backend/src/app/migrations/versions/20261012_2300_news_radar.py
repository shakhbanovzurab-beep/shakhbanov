"""Находки поискового радара: кандидат без ленты.

Радар — канал обнаружения, у которого нет ленты: поисковая модель называет
адреса, а источник находки определяется по домену из реестра. Поэтому
`news_candidates.feed_id` становится необязательным, и пустое значение
означает именно это — «нашёл радар», а не «лента потерялась».

Откат удаляет находки радара: вернуть обязательность, оставив строки без
ленты, нельзя, а приписать их чужой ленте значило бы соврать о том, как они
найдены.

Revision ID: 0045_news_radar
Revises: 0044_payments
Create Date: 2026-10-12 23:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0045_news_radar"
down_revision: str | Sequence[str] | None = "0044_payments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"


def upgrade() -> None:
    """Разрешает кандидата без ленты."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.alter_column("news_candidates", "feed_id", existing_type=sa.Uuid(), nullable=True)


def downgrade() -> None:
    """Убирает находки радара и возвращает ленту в обязательные поля."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.execute(sa.text("DELETE FROM news_candidates WHERE feed_id IS NULL"))
    op.alter_column("news_candidates", "feed_id", existing_type=sa.Uuid(), nullable=False)
