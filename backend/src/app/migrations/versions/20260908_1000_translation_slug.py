"""Адрес языковой версии.

Слаг был один на материал, и английская версия жила по транслитерации
русского заголовка: `/en/blog/lebon-psihologiya-narodov-i-mass`. В
англоязычной выдаче такая строка не значит ничего — ни ключевого слова, ни
темы, ни для человека, ни для краулера.

Столбец добавляется на языковую версию, а `posts.slug` остаётся опознавателем
материала: он стоит в путях API, в тегах кэша и в ссылках писем, и переносить
его в переводы значило бы переписать половину кодовой базы ради адреса.

Заполняется текущим адресом материала — все существующие ссылки продолжают
работать, и ни один адрес в этой миграции не меняется. Уникальность объявлена
парой «язык + слаг», а не одним слагом: у пяти статей рубрики Deploy русская и
английская версии живут по одному слагу и различаются только префиксом языка.

Revision ID: 0027_translation_slug
Revises: 0026_author_locale
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027_translation_slug"
down_revision: str | Sequence[str] | None = "0026_author_locale"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"


def upgrade() -> None:
    """Добавляет адрес языковой версии и заполняет его адресом материала."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    # Столбец создаётся допускающим NULL и запрещается после заполнения:
    # NOT NULL с самого начала потребовал бы значения по умолчанию, а
    # осмысленного значения по умолчанию у адреса не бывает.
    op.add_column("post_translations", sa.Column("slug", sa.String(length=200), nullable=True))
    op.execute(
        sa.text(
            "UPDATE post_translations AS t SET slug = p.slug FROM posts AS p WHERE p.id = t.post_id"
        )
    )
    op.alter_column("post_translations", "slug", nullable=False)
    op.create_index("ix_post_translations_slug", "post_translations", ["slug"])
    op.create_unique_constraint(
        "post_translation_locale_slug", "post_translations", ["locale", "slug"]
    )


def downgrade() -> None:
    """Убирает адрес языковой версии; адреса возвращаются к `posts.slug`."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.drop_constraint("post_translation_locale_slug", "post_translations", type_="unique")
    op.drop_index("ix_post_translations_slug", table_name="post_translations")
    op.drop_column("post_translations", "slug")
