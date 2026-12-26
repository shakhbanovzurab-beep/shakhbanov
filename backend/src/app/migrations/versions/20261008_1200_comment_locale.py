"""Комментарий принадлежит языковой версии материала.

До этой ревизии обсуждение было общим для материала, и русские реплики
стояли под английской статьёй, а английские — под русской. Языковая граница
сайта (STRATEGY T-60, T-63) обязана проходить и через написанное читателями.

Язык существующих реплик никто не записывал, поэтому он восстанавливается по
тексту: реплика без единой кириллической буквы, но с латиницей, под
материалом, у которого есть английская версия, считается английской.
Остальные — русские: русская версия основная, и обсуждение до появления
английских статей шло на ней.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037_comment_locale"
down_revision: str | Sequence[str] | None = "0036_news_draft_files"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCALE = sa.Enum("ru", "en", name="locale", native_enum=False, length=32)
_ROOTS_WHERE = sa.text("status = 'approved' AND parent_id IS NULL")


def upgrade() -> None:
    """Добавляет язык, восстанавливает его у прежних реплик и перестраивает индекс веток."""
    op.add_column(
        "comments",
        sa.Column("locale", _LOCALE, nullable=False, server_default="ru"),
    )
    op.execute(
        """
        UPDATE comments AS c SET locale = 'en'
        WHERE c.body_md !~ '[А-Яа-яЁё]'
          AND c.body_md ~ '[A-Za-z]'
          AND EXISTS (
              SELECT 1 FROM post_translations AS t
              WHERE t.post_id = c.post_id AND t.locale = 'en'
          )
        """
    )
    # Ответ живёт в ветке своего корня: язык ветки задаёт первая реплика, а не
    # алфавит короткого «+1» или ссылки в ответе.
    op.execute(
        """
        WITH RECURSIVE thread AS (
            SELECT id, locale FROM comments WHERE parent_id IS NULL
            UNION ALL
            SELECT c.id, thread.locale FROM comments AS c
            JOIN thread ON c.parent_id = thread.id
        )
        UPDATE comments AS c SET locale = thread.locale
        FROM thread WHERE thread.id = c.id AND c.locale <> thread.locale
        """
    )
    op.alter_column("comments", "locale", server_default=None)
    op.drop_index("ix_comments_post_roots", table_name="comments")
    op.create_index(
        "ix_comments_post_roots",
        "comments",
        ["post_id", "locale", sa.text("ups DESC"), "created_at"],
        postgresql_where=_ROOTS_WHERE,
    )


def downgrade() -> None:
    """Возвращает общее обсуждение материала."""
    op.drop_index("ix_comments_post_roots", table_name="comments")
    op.create_index(
        "ix_comments_post_roots",
        "comments",
        ["post_id", sa.text("ups DESC"), "created_at"],
        postgresql_where=_ROOTS_WHERE,
    )
    op.drop_column("comments", "locale")
