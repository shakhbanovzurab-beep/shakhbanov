"""seo description repair

Перегенерирует описания, не проходящие собственный контракт сайта.

Поле было заполнено у всех переводов, и прежние проверки на этом
заканчивались. У `gradientnyy-spusk` в нём лежала 295-символьная склейка
заголовка H2 с первым предложением тела: генератор заменял все теги пробелом
и резал результат по счётчику символов. Чинить нужно было и генератор
(`app.shared.content.seo_description`), и уже записанные данные — это вторая
половина.

Правится только то, что нарушает контракт: длиннее лимита или пусто при
наличии тела. Описание, написанное редакцией и укладывающееся в лимит, не
трогается — миграция не имеет права переписывать чужой текст.

Revision ID: 0014_seo_description_repair
Revises: 0013_redirects
Create Date: 2026-09-02 23:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.shared.seo_text import SEO_DESCRIPTION_LIMIT, seo_description

revision: str = "0014_seo_description_repair"
down_revision: str | None = "0013_redirects"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TRANSLATIONS = sa.table(
    "post_translations",
    sa.column("id", sa.Uuid),
    sa.column("body_html", sa.Text),
    sa.column("seo_description", sa.String),
)


def upgrade() -> None:
    """Переписывает описания, нарушающие контракт."""
    connection = op.get_bind()
    rows = connection.execute(
        sa.select(_TRANSLATIONS.c.id, _TRANSLATIONS.c.body_html, _TRANSLATIONS.c.seo_description),
    ).all()

    for row in rows:
        current = row.seo_description or ""
        if current and len(current) <= SEO_DESCRIPTION_LIMIT:
            continue
        repaired = seo_description(row.body_html or "")
        if not repaired or repaired == current:
            continue
        connection.execute(
            sa.update(_TRANSLATIONS)
            .where(_TRANSLATIONS.c.id == row.id)
            .values(seo_description=repaired),
        )


def downgrade() -> None:
    """Откат невозможен: прежние значения были дефектными и не сохраняются."""
