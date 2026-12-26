"""user consent fields

Revision ID: 0005_user_consents
Revises: 0004_reading_duration
Create Date: 2026-09-01 15:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_user_consents"
down_revision: str | None = "0004_reading_duration"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Добавляет отметки согласий, данных при регистрации.

    Колонки nullable: у аккаунтов, заведённых до появления чекбоксов, согласия
    не собирались, и подставлять им дату задним числом нельзя.
    """
    op.add_column(
        "users",
        sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("marketing_consent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("users", sa.Column("consent_ip", sa.String(length=45), nullable=True))


def downgrade() -> None:
    """Убирает отметки согласий."""
    op.drop_column("users", "consent_ip")
    op.drop_column("users", "marketing_consent_at")
    op.drop_column("users", "terms_accepted_at")
