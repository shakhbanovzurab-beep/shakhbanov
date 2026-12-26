"""feedback messages

Таблица обращений формы «Есть вопрос».

Обращение хранится, а не только пересылается письмом. Причина не в удобстве:
152-ФЗ требует от оператора уметь показать, когда именно субъект дал согласие
и на какой текст. `consented_at` и `policy_revision` — это доказательство,
а письмо, ушедшее в чужой почтовый ящик, доказательством не является.

Индекс по адресу нужен для обратного разбора: «покажите всё, что у вас есть
про меня» — законный запрос субъекта (ст. 14), и отвечать на него полным
просмотром таблицы значит отвечать долго.

Revision ID: 0018_feedback_messages
Revises: 0017_leo_graph_checkpoints
Create Date: 2026-09-05 14:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_feedback_messages"
down_revision: str | Sequence[str] | None = "0017_leo_graph_checkpoints"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Создаёт таблицу обращений."""
    op.create_table(
        "feedback_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "locale",
            sa.Enum("ru", "en", name="locale", native_enum=False, length=32),
            nullable=False,
        ),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("policy_revision", sa.String(length=32), nullable=False),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_feedback_messages")),
    )
    op.create_index(
        op.f("ix_feedback_messages_created_at"),
        "feedback_messages",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_feedback_messages_email"),
        "feedback_messages",
        ["email"],
        unique=False,
    )


def downgrade() -> None:
    """Убирает таблицу обращений целиком."""
    op.drop_index(op.f("ix_feedback_messages_email"), table_name="feedback_messages")
    op.drop_index(op.f("ix_feedback_messages_created_at"), table_name="feedback_messages")
    op.drop_table("feedback_messages")
