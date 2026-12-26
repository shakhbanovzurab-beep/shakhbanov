"""Новостная машина: черновики, языковые версии и атомарные утверждения.

Этап письма. Три таблицы, и у каждой есть причина существовать отдельно.

**Черновик — версия, а не перезапись.** Доработка порождает новую версию,
прежняя остаётся. Иначе нельзя ответить, что именно проверяющий забраковал в
прошлый раз, а без этого доработка превращается в лотерею: модель правит
наугад, и никто не видит, стало ли лучше.

**Языковая версия — отдельная строка, а не колонка.** Английский текст пишется
из того же пакета фактов отдельным вызовом, а не переводится с русского.
Перевод новостного текста звучит переводом, заголовок в англоязычной выдаче
строится иначе, а слаг обязан быть из английских слов — так требует §5.1
правил проекта. Общее у версий — факты, а не формулировки.

**Утверждение — единица проверки.** Не абзац и не предложение: «контекст 2 млн
токенов» проверяемо, а предложение, где это сказано между делом, — нет.
Разбирает текст на атомы модель, но сверяет их код: поиск подстроки для цитаты,
сравнение значения с единицей для числа. Проверку фактов нельзя доверять той
же способности, которая эти факты сочиняет.

Revision ID: 0034_news_writing
Revises: 0033_news_entities
Create Date: 2026-09-15 14:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0034_news_writing"
down_revision: str | Sequence[str] | None = "0033_news_entities"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"

_DRAFT_STATES = ("writing", "checking", "revising", "ready", "failed")
_CLAIM_KINDS = ("number", "date", "quote", "entity", "spec", "attribution", "causal")
_CLAIM_STATUSES = ("supported", "unsupported", "conflicting", "removed", "uncheckable")
_LOCALES = ("ru", "en")


def _enum(values: tuple[str, ...], name: str) -> sa.Enum:
    """VARCHAR с проверкой значений — как везде в этой схеме."""
    return sa.Enum(*values, native_enum=False, length=32, name=name)


def upgrade() -> None:
    """Заводит черновики, их языковые версии и утверждения."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    _drafts()
    _locales()
    _claims()


def _drafts() -> None:
    """Попытка написать статью о событии."""
    op.create_table(
        "news_drafts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.SmallInteger(), nullable=False, server_default="1"),
        sa.Column("state", _enum(_DRAFT_STATES, "newsdraftstate"), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        sa.Column("rounds", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("quality", postgresql.JSONB(), nullable=True),
        sa.Column("failure", sa.String(length=120), nullable=True),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
    )
    op.create_index("ix_news_drafts_created_at", "news_drafts", ["created_at"])
    op.create_index("ix_news_drafts_event_id", "news_drafts", ["event_id"])
    op.create_index("ix_news_drafts_state", "news_drafts", ["state"])
    op.create_unique_constraint("uq_news_drafts_event_id", "news_drafts", ["event_id", "version"])


def _locales() -> None:
    """Языковая версия черновика."""
    op.create_table(
        "news_draft_locales",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "draft_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_drafts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("locale", _enum(_LOCALES, "locale"), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("slug", sa.String(length=200), nullable=False),
        sa.Column("lead", sa.Text(), nullable=False),
        sa.Column("body_md", sa.Text(), nullable=False),
        sa.Column("seo", postgresql.JSONB(), nullable=True),
        sa.Column("similarity_to_source", sa.Float(), nullable=False, server_default="0"),
        sa.Column("readability", sa.Float(), nullable=False, server_default="0"),
        sa.Column("file_path", sa.String(length=500), nullable=True),
    )
    op.create_index("ix_news_draft_locales_created_at", "news_draft_locales", ["created_at"])
    op.create_index("ix_news_draft_locales_draft_id", "news_draft_locales", ["draft_id"])
    op.create_unique_constraint(
        "uq_news_draft_locales_draft_id",
        "news_draft_locales",
        ["draft_id", "locale"],
    )


def _claims() -> None:
    """Атомарные утверждения и их судьба при сверке."""
    op.create_table(
        "news_claims",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "draft_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_drafts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("locale", _enum(_LOCALES, "locale"), nullable=False),
        sa.Column("kind", _enum(_CLAIM_KINDS, "newsclaimkind"), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("normalized", postgresql.JSONB(), nullable=True),
        sa.Column(
            "evidence_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_evidence.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", _enum(_CLAIM_STATUSES, "newsclaimstatus"), nullable=False),
        sa.Column("note", sa.String(length=300), nullable=True),
    )
    op.create_index("ix_news_claims_created_at", "news_claims", ["created_at"])
    op.create_index("ix_news_claims_draft_id", "news_claims", ["draft_id"])
    op.create_index("ix_news_claims_evidence_id", "news_claims", ["evidence_id"])
    op.create_index("ix_news_claims_kind", "news_claims", ["kind"])
    op.create_index("ix_news_claims_status", "news_claims", ["status"])
    op.create_index("ix_news_claims_draft_status", "news_claims", ["draft_id", "status"])


def downgrade() -> None:
    """Убирает всё, что добавил этап письма."""
    op.drop_table("news_claims")
    op.drop_table("news_draft_locales")
    op.drop_table("news_drafts")
