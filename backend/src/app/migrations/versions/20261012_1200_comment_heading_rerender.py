"""comment heading rerender

Пересобирает HTML комментариев, в которых есть заголовки.

Редактор комментария предлагал заголовки, а разбор Markdown на сервере
правило `heading` не включал: «# Спасибо!» сохранялось абзацем с решёткой.
Чинить нужно было и разбор (`app.shared.content.render_user_markdown`), и уже
записанный `body_html` — это вторая половина.

Трогаются только комментарии со строкой-заголовком в исходнике. Удалённые
автором (пустой `body_md` и заглушка вместо текста) под условие не попадают.

Revision ID: 0040_comment_heading_rerender
Revises: 0039_indexnow_journal
Create Date: 2026-10-12 12:00

"""

import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.shared.content import render_user_markdown

revision: str = "0040_comment_heading_rerender"
down_revision: str | Sequence[str] | None = "0039_indexnow_journal"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COMMENTS = sa.table(
    "comments",
    sa.column("id", sa.Uuid),
    sa.column("body_md", sa.Text),
    sa.column("body_html", sa.Text),
)

# Строка заголовка ATX — та, что создаёт редактор: решётки, пробел, текст.
_HEADING_LINE = re.compile(r"^ {0,3}#{1,6}[ \t]+\S", re.MULTILINE)


def upgrade() -> None:
    """Перерисовывает комментарии, в исходнике которых есть заголовок."""
    connection = op.get_bind()
    rows = connection.execute(
        sa.select(_COMMENTS.c.id, _COMMENTS.c.body_md, _COMMENTS.c.body_html).where(
            _COMMENTS.c.body_md.contains("#"),
        ),
    ).all()

    for row in rows:
        if not _HEADING_LINE.search(row.body_md):
            continue
        html = render_user_markdown(row.body_md)
        if html == row.body_html:
            continue
        connection.execute(
            sa.update(_COMMENTS).where(_COMMENTS.c.id == row.id).values(body_html=html),
        )


def downgrade() -> None:
    """Откат не нужен: прежний HTML был дефектным и не сохраняется."""
