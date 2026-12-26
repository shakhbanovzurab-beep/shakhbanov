"""Черновик новости хранит готовый файл, а не путь к нему.

Выяснилось на прод-развёртывании, а не на бумаге: у воркера нет ни
репозитория, ни каталога `content/`, ни git — образ собран из одного
`backend/`, а `/app` намеренно неизменяем и принадлежит root, тогда как
процесс работает от `appuser`. Машина, как она была написана, не смогла бы ни
выгрузить черновик в файл, ни записать материал в историю.

Разделение проходит здесь: **текст рождается в воркере, файл появляется на
хосте**. Воркер складывает готовое содержимое файла в базу, а выпуск —
запись файла, коммит и публикация — идёт тем же путём, что у человека:
одноразовый контейнер с примонтированным репозиторием
(`deploy/scripts/news.sh publish`), как это давно сделано для
`deploy/scripts/publish.sh`.

Поэтому в языковой версии появляются два поля: имя файла и его содержимое
целиком. Содержимое хранится дословно, а не пересобирается при выпуске:
проверку фактов и гейты прошёл конкретный текст, и выпускать обязаны его, а
не его повторный рендер.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036_news_draft_files"
down_revision: str | Sequence[str] | None = "0035_news_publications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Добавляет имя и содержимое файла языковой версии."""
    op.add_column(
        "news_draft_locales",
        sa.Column("file_name", sa.String(length=200), nullable=True),
    )
    op.add_column(
        "news_draft_locales",
        sa.Column("file_text", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    """Убирает их."""
    op.drop_column("news_draft_locales", "file_text")
    op.drop_column("news_draft_locales", "file_name")
