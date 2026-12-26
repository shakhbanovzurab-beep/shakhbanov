"""post slug history

Прежние адреса материала, чтобы смена слага уходила 301-м, а не 404-м.
Существующие материалы историю не получают: их адреса ещё не менялись.

Revision ID: 0011_post_slug_history
Revises: 0010_reactions_per_emoji
Create Date: 2026-09-02 17:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_post_slug_history"
down_revision: str | None = "0010_reactions_per_emoji"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Заводит таблицу прежних адресов.

    Уникальность слага здесь та же, что в `posts`: один адрес не может
    вести сразу на два материала, иначе редирект стал бы неоднозначным.
    """
    op.create_table(
        "post_slug_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["posts.id"],
            name="fk_post_slug_history_post_id_posts",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_post_slug_history"),
    )
    op.create_index("ix_post_slug_history_post_id", "post_slug_history", ["post_id"])
    op.create_index(
        "ix_post_slug_history_slug",
        "post_slug_history",
        ["slug"],
        unique=True,
    )


def downgrade() -> None:
    """Убирает историю адресов целиком."""
    op.drop_table("post_slug_history")
