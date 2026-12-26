"""leo agent actions

Журнал действий агента в интерфейсе читателя.

До него единственным следом было `leo_tool_calls` — имя инструмента и сводка
одной строкой. По ним не ответить на вопрос, который читатель задаёт первым:
«что ты поменял в моём ноутбуке». Здесь записано, что именно, в каком блоке,
что было до и что стало, и чем кончился запуск.

Код читателя хранится в этой таблице — и только в ней. В журнал приложения он
не попадает никогда: логи читают походя и хранят иначе, а это его данные,
ровно как его реплики в диалоге. Удаляется он вместе с диалогом, каскадом.

Revision ID: 0020_leo_agent_actions
Revises: 0019_lab_exercises
Create Date: 2026-09-05 18:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0020_leo_agent_actions"
down_revision: str | Sequence[str] | None = "0019_lab_exercises"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Заводит журнал действий агента."""
    op.create_table(
        "leo_actions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("leo_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("leo_messages.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("block_id", sa.String(length=128), nullable=True),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("before", sa.Text(), nullable=True),
        sa.Column("after", sa.Text(), nullable=True),
        sa.Column("step_index", sa.Integer(), nullable=False),
    )
    op.create_index("ix_leo_actions_conv_created", "leo_actions", ["conversation_id", "created_at"])
    op.create_index("ix_leo_actions_message_id", "leo_actions", ["message_id"])


def downgrade() -> None:
    """Убирает журнал действий."""
    op.drop_table("leo_actions")
