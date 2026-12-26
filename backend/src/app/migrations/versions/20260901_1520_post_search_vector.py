"""post translations search vector

Revision ID: 0007_search_vector
Revises: 0006_login_codes
Create Date: 2026-09-01 15:20:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_search_vector"
down_revision: str | None = "0006_login_codes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Копия выражения из app.features.posts.models.SEARCH_VECTOR_SQL. Ревизия —
# снимок схемы на момент выката и не должна меняться вслед за моделью:
# импорт из кода превратил бы уже применённую миграцию в движущуюся цель.
# Имя словаря стоит литералом в самом вызове to_tsvector, а ветвление по языку
# вынесено наружу: иначе выражение не immutable и GENERATED-столбец отвергается.
SEARCH_VECTOR_SQL = (
    "CASE WHEN locale = 'en' THEN "
    "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(lead, '')), 'B') || "
    "setweight(to_tsvector('english', coalesce(body_md, '')), 'C') "
    "ELSE "
    "setweight(to_tsvector('russian', coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('russian', coalesce(lead, '')), 'B') || "
    "setweight(to_tsvector('russian', coalesce(body_md, '')), 'C') END"
)


def upgrade() -> None:
    """Хранимый поисковый вектор и GIN-индекс по нему.

    До этого to_tsvector считался по телу каждой статьи в момент запроса, и
    индексу не за что было зацепиться — поиск шёл последовательным сканом.
    Добавление столбца переписывает таблицу и держит на ней блокировку: на
    объёмах блога это секунды, на порядок больших — нужен CONCURRENTLY.
    """
    op.add_column(
        "post_translations",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(SEARCH_VECTOR_SQL, persisted=True),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_post_translations_search_vector",
        "post_translations",
        ["search_vector"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    """Убирает индекс и вычисляемый столбец."""
    op.drop_index("ix_post_translations_search_vector", table_name="post_translations")
    op.drop_column("post_translations", "search_vector")
