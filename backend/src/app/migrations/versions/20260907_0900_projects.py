"""projects

Таблица проектов автора и перенос в неё единственного проекта, который до
этой ревизии жил константой во фронтенде.

Содержимое карточки вписано в саму ревизию, а не импортируется из кода
фронтенда: это разовый перенос, и он обязан остаться таким, каким его
применили. Константа в приложении меняется, применённая миграция — нет.

Логотип остаётся файлом статики фронтенда (`/projects/whisperer.webp`):
переносить уже лежащий в репозитории файл в объектное хранилище ради
единообразия значило бы менять адрес работающей картинки без повода. Новые
проекты будут ссылаться на хранилище — модель хранит адрес, а не место.

Revision ID: 0025_projects
Revises: 0024_profile_links
Create Date: 2026-09-07 09:00

"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0025_projects"
down_revision: str | Sequence[str] | None = "0024_profile_links"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WHISPERER_RU = (
    "AI-рабочее пространство для встреч и знаний: подсказывает прямо на созвоне, "
    "а после превращает сказанное в заметки, документы и задачи. Встречи, база "
    "знаний, календарь и файлы живут в одном контексте вместо пяти приложений."
)
WHISPERER_EN = (
    "An AI workspace for meetings and knowledge: it prompts you during the call and "
    "turns what was said into notes, documents and tasks afterwards. Meetings, the "
    "knowledge base, the calendar and files share one context instead of five apps."
)


def upgrade() -> None:
    """Заводит таблицу проектов и переносит в неё Whisperer."""
    table = op.create_table(
        "projects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("slug", sa.String(length=140), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("href", sa.String(length=500), nullable=False),
        sa.Column("domain", sa.String(length=200), nullable=False),
        sa.Column("logo_url", sa.String(length=500), nullable=False),
        sa.Column("since_year", sa.Integer(), nullable=False),
        sa.Column("summary_ru", sa.Text(), nullable=False),
        sa.Column("summary_en", sa.Text(), nullable=False),
        sa.Column("stack", postgresql.JSONB(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_published", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_projects_slug", "projects", ["slug"], unique=True)
    op.create_index("ix_projects_is_published", "projects", ["is_published"])
    op.create_index("ix_projects_created_at", "projects", ["created_at"])

    # Идентификатор и метки времени считаются здесь, а не выражением SQL:
    # `bulk_insert` подставляет значения, а не исполняет выражения, и
    # `gen_random_uuid()` уехал бы в столбец строкой.
    now = datetime.now(UTC)
    op.bulk_insert(
        table,
        [
            {
                "id": uuid4(),
                "created_at": now,
                "updated_at": now,
                "slug": "whisperer",
                "name": "Whisperer",
                "href": "https://whisperer.one/",
                "domain": "whisperer.one",
                "logo_url": "/projects/whisperer.webp",
                "since_year": 2025,
                "summary_ru": WHISPERER_RU,
                "summary_en": WHISPERER_EN,
                "stack": ["LLM", "Speech-to-Text", "RAG"],
                "position": 0,
                "is_published": True,
            },
        ],
    )


def downgrade() -> None:
    """Убирает таблицу проектов вместе с их содержимым."""
    op.drop_table("projects")
