"""Новостная машина: выпущенные материалы.

Строка на событие, а не на выпуск, и это главное в таблице. Одно событие —
одна статья; развитие истории правит ту же статью и двигает дату, а не заводит
вторую. Уникальность по событию — то, что делает повторный прогон безопасным:
машина, дважды решившая написать об одном и том же, второй раз обновит, а не
опубликует.

`retracted_at` существует потому, что издание обязано уметь ошибаться вслух.
Опровергнутая статья не удаляется: тихое удаление лишает читателя возможности
узнать, что его ввели в заблуждение, — и делает это молча, то есть хуже самой
ошибки.

Ссылка на материал мягкая (`SET NULL`): материал живёт в файле и в базе
материалов, и снятие его с публикации не должно стирать память о том, что
машина о нём написала.

Revision ID: 0035_news_publications
Revises: 0034_news_writing
Create Date: 2026-09-15 18:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0035_news_publications"
down_revision: str | Sequence[str] | None = "0034_news_writing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"


def upgrade() -> None:
    """Заводит таблицу выпущенных материалов."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.create_table(
        "news_publications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "draft_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_drafts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "post_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("posts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("ru_path", sa.String(length=500), nullable=False),
        sa.Column("en_path", sa.String(length=500), nullable=True),
        sa.Column("commit_sha", sa.String(length=64), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revisions", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("retracted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retraction_reason", sa.Text(), nullable=True),
    )
    op.create_index("ix_news_publications_created_at", "news_publications", ["created_at"])
    op.create_index("ix_news_publications_event_id", "news_publications", ["event_id"])
    op.create_index("ix_news_publications_draft_id", "news_publications", ["draft_id"])
    op.create_index("ix_news_publications_post_id", "news_publications", ["post_id"])
    op.create_unique_constraint(
        "uq_news_publications_event_id",
        "news_publications",
        ["event_id"],
    )


def downgrade() -> None:
    """Убирает таблицу выпущенных материалов."""
    op.drop_table("news_publications")
