"""comment vote counters

Revision ID: 0009_comment_votes
Revises: 0008_post_chunks
Create Date: 2026-09-02 10:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_comment_votes"
down_revision: str | None = "0008_post_chunks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Разводит голоса «за» и «против» по отдельным счётчикам.

    Раньше в `score` лежала чистая сумма, и минус одного читателя стирал плюс
    другого. Существующие значения переносятся как есть: положительный счёт
    был перевесом плюсов, отрицательный — перевесом минусов, точнее из суммы
    уже не восстановить.
    """
    op.add_column("comments", sa.Column("ups", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("comments", sa.Column("downs", sa.Integer(), nullable=False, server_default="0"))
    op.execute(
        "UPDATE comments SET ups = GREATEST(score, 0), downs = GREATEST(-score, 0)",
    )
    op.drop_column("comments", "score")


def downgrade() -> None:
    """Возвращает единую сумму голосов."""
    op.add_column("comments", sa.Column("score", sa.Integer(), nullable=False, server_default="0"))
    op.execute("UPDATE comments SET score = ups - downs")
    op.drop_column("comments", "ups")
    op.drop_column("comments", "downs")
