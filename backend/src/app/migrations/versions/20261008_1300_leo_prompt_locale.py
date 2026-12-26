"""Системный промпт Leo принадлежит языковой версии.

До этой ревизии активный промпт был один на оба языка: правка из админки
доставалась и английскому диалогу, и английский читатель получал агента,
которого учили по-русски. Теперь у промпта есть язык, и узел `observe` берёт
активный промпт той версии, в которой идёт диалог.

Язык прежних строк не записывался. Промпт Leo по умолчанию написан
по-русски, и редактировали его в русской админке, поэтому прежние строки
считаются русскими: английская версия до появления своего промпта работает на
промпте по умолчанию — английском.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038_leo_prompt_locale"
down_revision: str | Sequence[str] | None = "0037_comment_locale"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCALE = sa.Enum("ru", "en", name="locale", native_enum=False, length=32)


def upgrade() -> None:
    """Добавляет язык промпта; прежние промпты — русские."""
    op.add_column(
        "leo_system_prompts",
        sa.Column("locale", _LOCALE, nullable=False, server_default="ru"),
    )
    op.alter_column("leo_system_prompts", "locale", server_default=None)
    op.create_index(
        op.f("ix_leo_system_prompts_locale"),
        "leo_system_prompts",
        ["locale"],
        unique=False,
    )


def downgrade() -> None:
    """Возвращает один промпт на оба языка."""
    op.drop_index(op.f("ix_leo_system_prompts_locale"), table_name="leo_system_prompts")
    op.drop_column("leo_system_prompts", "locale")
