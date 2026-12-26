"""reactions once per emoji

Читатель ставит столько реакций, сколько захочет, но каждый смайл — по разу.
Прежнее правило разрешало ему ровно одну реакцию на материал, и вторая
подменяла первую.

Revision ID: 0010_reactions_per_emoji
Revises: 0009_comment_votes
Create Date: 2026-09-02 15:00

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010_reactions_per_emoji"
down_revision: str | None = "0009_comment_votes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Переносит уникальность с пары на тройку с эмодзи."""
    op.drop_constraint("reaction_once_per_user", "reactions", type_="unique")
    op.create_unique_constraint(
        "reaction_once_per_emoji",
        "reactions",
        ["post_id", "user_id", "emoji"],
    )


def downgrade() -> None:
    """Возвращает одну реакцию на читателя.

    Лишние строки удаляются до создания ограничения: при нескольких реакциях
    одного читателя оно иначе не встанет. Остаётся самая ранняя — та, что
    была бы единственной при старом правиле.
    """
    op.execute(
        """
        DELETE FROM reactions a
        USING reactions b
        WHERE a.post_id = b.post_id
          AND a.user_id = b.user_id
          AND (a.created_at, a.id) > (b.created_at, b.id)
        """,
    )
    op.drop_constraint("reaction_once_per_emoji", "reactions", type_="unique")
    op.create_unique_constraint("reaction_once_per_user", "reactions", ["post_id", "user_id"])
