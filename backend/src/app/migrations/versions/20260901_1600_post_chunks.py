"""post chunks for semantic search

Revision ID: 0008_post_chunks
Revises: 0007_search_vector
Create Date: 2026-09-01 16:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_post_chunks"
down_revision: str | None = "0007_search_vector"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Таблица чанков: источник истины для семантического поиска."""
    op.create_table(
        "post_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column(
            "locale",
            sa.Enum("ru", "en", name="locale", native_enum=False, length=32),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("heading_path", sa.String(length=500), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("embedding_model", sa.String(length=200), nullable=True),
        sa.Column("embedded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], name="fk_post_chunks_post_id_posts", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_post_chunks"),
        sa.UniqueConstraint("post_id", "locale", "position", name="post_chunk_position"),
    )
    op.create_index("ix_post_chunks_post_id", "post_chunks", ["post_id"])
    op.create_index("ix_post_chunks_locale", "post_chunks", ["locale"])
    op.create_index("ix_post_chunks_created_at", "post_chunks", ["created_at"])
    op.create_index("ix_post_chunks_locale_hash", "post_chunks", ["locale", "content_hash"])


def downgrade() -> None:
    """Убирает таблицу чанков целиком."""
    op.drop_table("post_chunks")
