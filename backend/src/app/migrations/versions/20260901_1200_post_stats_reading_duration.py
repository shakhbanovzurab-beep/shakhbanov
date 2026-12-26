"""post stats reading duration

Revision ID: 0004_reading_duration
Revises: eb34fa954215
Create Date: 2026-09-01 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_reading_duration"
down_revision: str | None = "eb34fa954215"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Добавляет знаменатель и сумму для средней продолжительности чтения."""
    op.add_column(
        "post_stats",
        sa.Column("total_dwell_seconds", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "post_stats",
        sa.Column("read_sessions", sa.BigInteger(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    """Убирает счётчики продолжительности чтения."""
    op.drop_column("post_stats", "read_sessions")
    op.drop_column("post_stats", "total_dwell_seconds")
