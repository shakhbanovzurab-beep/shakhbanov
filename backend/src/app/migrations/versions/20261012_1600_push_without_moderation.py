"""Звонарь: решения модератора больше не уходят push — категория убрана.

Решение по комментарию — ответ на действие самого читателя, и будить ради
него телефон незачем: оно остаётся в колокольчике. Переключатель категории
без событий за ним был бы обещанием, которое ничего не значит, поэтому
столбец уходит, а не остаётся висеть.

Revision ID: 0042_push_without_moderation
Revises: 0041_push_notifications
Create Date: 2026-10-12 16:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0042_push_without_moderation"
down_revision: str | Sequence[str] | None = "0041_push_notifications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"


def upgrade() -> None:
    """Убирает переключатель push о решениях модератора."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.drop_column("user_settings", "push_moderation")


def downgrade() -> None:
    """Возвращает переключатель включённым у всех."""
    op.add_column(
        "user_settings",
        sa.Column("push_moderation", sa.Boolean(), server_default="true", nullable=False),
    )
