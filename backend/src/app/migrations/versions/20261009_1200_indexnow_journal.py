"""Гонец: журнал IndexNow — что сказано поисковикам и каждая отправка.

`indexnow_urls` — по строке на адрес: последнее отправленное состояние
(живой или ушедший, с `lastmod`) и ожидающее изменение с причиной, по которой
оно не ушло. По этой таблице сверка понимает, что изменилось с прошлого раза,
и потому повторная публикация без правки текста ничего не шлёт (T-51).

`indexnow_batches` — журнал отправок: адреса целиком, ответ узла, попытки.
Вопрос «сообщили ли мы поисковикам об этой правке» решается чтением таблицы,
а не поиском по логам контейнера.

Ревизия только заводит таблицы. Пустой журнал автоматическую отправку не
включает: первый прогон на боевом хосте — только руками (`indexnow.sh seed`
или `sync --bulk`), см. `docs/guides/indexnow.md`.

Revision ID: 0039_indexnow_journal
Revises: 0038_leo_prompt_locale
Create Date: 2026-10-09 12:00

"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0039_indexnow_journal"
down_revision: str | Sequence[str] | None = "0038_leo_prompt_locale"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"
_KIND = sa.Enum("live", "gone", name="urlkind", native_enum=False, length=32)


def _stamps() -> list[sa.Column[Any]]:
    """Первичный ключ и метки времени — как у всех таблиц проекта."""
    return [
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    """Заводит журнал адресов и журнал отправок."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.create_table(
        "indexnow_urls",
        *_stamps(),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("notified_kind", _KIND, nullable=True),
        sa.Column("notified_lastmod", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pending_kind", _KIND, nullable=True),
        sa.Column("pending_lastmod", sa.DateTime(timezone=True), nullable=True),
        sa.Column("problem", sa.String(length=500), nullable=True),
        sa.Column("problem_since", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_indexnow_urls_url", "indexnow_urls", ["url"], unique=True)
    op.create_index("ix_indexnow_urls_created_at", "indexnow_urls", ["created_at"])

    op.create_table(
        "indexnow_batches",
        *_stamps(),
        sa.Column("reason", sa.String(length=32), nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("url_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("urls", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status_code", sa.SmallInteger(), nullable=True),
        sa.Column("attempts", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("error", sa.String(length=500), nullable=True),
    )
    op.create_index("ix_indexnow_batches_created_at", "indexnow_batches", ["created_at"])


def downgrade() -> None:
    """Убирает журнал Гонца."""
    op.drop_index("ix_indexnow_batches_created_at", table_name="indexnow_batches")
    op.drop_table("indexnow_batches")
    op.drop_index("ix_indexnow_urls_created_at", table_name="indexnow_urls")
    op.drop_index("ix_indexnow_urls_url", table_name="indexnow_urls")
    op.drop_table("indexnow_urls")
