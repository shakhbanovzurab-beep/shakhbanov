"""Новостная машина: доказательства, сущности и решения.

Этап оценки. Здесь появляется то, без чего нельзя ответить на два вопроса:
«на что мы опираемся» и «почему поступили так».

Доказательство отдельно от кандидата. Кандидат — найденная ссылка, и текст ему
нужен ровно чтобы решить, интересно ли. Доказательство — сохранённый текст
страницы на момент чтения, и он обязан пережить правку оригинала: издание
меняет статью молча, а сослаться мы должны на то, что видели. Отпечаток текста
лежит рядом именно для этого.

Решения — таблица только на запись. Вопрос «почему эта новость не вышла»
задают через месяц, и ответом должен быть снимок оценки, а не пересказ по
памяти. Поэтому `score_snapshot` хранит разбор целиком, включая составляющие,
которые на решение не повлияли: по ним видно, что порог двигать не надо.

Значимость сущности ставится руками. Вопрос «насколько важно, что это сказал
именно он» редакционный, и выводить его из частоты упоминаний значит путать
важность с шумом: чаще всех упоминают тех, о ком пишут все, а новостью бывает
первое слово незаметного.

Revision ID: 0032_news_judgement
Revises: 0031_news_sources
Create Date: 2026-09-15 09:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0032_news_judgement"
down_revision: str | Sequence[str] | None = "0031_news_sources"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"

_EVENT_KINDS = (
    "launch",
    "research",
    "funding",
    "policy",
    "incident",
    "partnership",
    "personnel",
    "rumor",
    "not_news",
)
_DECISIONS = ("publish", "hold", "update", "reject")
_ENTITY_KINDS = ("org", "product", "person", "model", "chip", "country")


def _enum(values: tuple[str, ...], name: str) -> sa.Enum:
    """VARCHAR с проверкой значений — как везде в этой схеме."""
    return sa.Enum(*values, native_enum=False, length=32, name=name)


def upgrade() -> None:
    """Заводит доказательства, реестр сущностей и журнал решений."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    _event_columns()
    _evidence()
    _entities()
    _decisions()


def _event_columns() -> None:
    """Событие узнаёт свой род и свою уверенность.

    Колонка `entities` переименована в `names`: там лежат имена как есть в
    тексте, а не ссылки на реестр. Слияние событий происходит раньше, чем
    имена нормализуются, и ждать реестр значило бы не слить событие из-за
    незнакомого стартапа.
    """
    op.alter_column("news_events", "entities", new_column_name="names")
    op.add_column(
        "news_events",
        sa.Column("kind", _enum(_EVENT_KINDS, "newseventkind"), nullable=True),
    )
    op.add_column("news_events", sa.Column("triaged_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("news_events", sa.Column("gist", sa.String(length=400), nullable=True))
    op.add_column(
        "news_events",
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
    )
    op.create_index("ix_news_events_kind", "news_events", ["kind"])


def _evidence() -> None:
    """Сохранённый текст страницы на момент чтения."""
    op.create_table(
        "news_evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "candidate_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_candidates.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("url", sa.String(length=1000), nullable=False),
        sa.Column("url_hash", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("tier", sa.SmallInteger(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_news_evidence_created_at", "news_evidence", ["created_at"])
    op.create_index("ix_news_evidence_event_id", "news_evidence", ["event_id"])
    op.create_index("ix_news_evidence_source_id", "news_evidence", ["source_id"])
    op.create_index("ix_news_evidence_candidate_id", "news_evidence", ["candidate_id"])
    op.create_unique_constraint(
        "uq_news_evidence_event_id",
        "news_evidence",
        ["event_id", "url_hash"],
    )


def _entities() -> None:
    """Реестр имён и их связь с событиями."""
    op.create_table(
        "news_entities",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kind", _enum(_ENTITY_KINDS, "newsentitykind"), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "aliases",
            postgresql.ARRAY(sa.String(length=120)),
            nullable=False,
            server_default="{}",
        ),
        sa.Column("importance", sa.Float(), nullable=False, server_default="0.3"),
        sa.Column("wikidata_id", sa.String(length=32), nullable=True),
    )
    op.create_index("ix_news_entities_created_at", "news_entities", ["created_at"])
    op.create_index("ix_news_entities_name", "news_entities", ["name"], unique=True)
    op.create_index("ix_news_entities_kind", "news_entities", ["kind"])

    op.create_table(
        "news_event_entities",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_events.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "entity_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_entities.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("role", sa.String(length=16), nullable=False, server_default="mention"),
    )
    op.create_index("ix_news_event_entities_created_at", "news_event_entities", ["created_at"])
    op.create_index("ix_news_event_entities_entity_id", "news_event_entities", ["entity_id"])


def _decisions() -> None:
    """Журнал решений: только запись, никогда правка."""
    op.create_table(
        "news_decisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("decision", _enum(_DECISIONS, "newsdecision"), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=False),
        sa.Column("score_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("actor", sa.String(length=64), nullable=False, server_default="machine"),
    )
    op.create_index("ix_news_decisions_created_at", "news_decisions", ["created_at"])
    op.create_index("ix_news_decisions_event_id", "news_decisions", ["event_id"])
    op.create_index("ix_news_decisions_decision", "news_decisions", ["decision"])
    op.create_index(
        "ix_news_decisions_event_made",
        "news_decisions",
        ["event_id", "created_at"],
    )


def downgrade() -> None:
    """Убирает всё, что добавил этап оценки."""
    op.drop_table("news_decisions")
    op.drop_table("news_event_entities")
    op.drop_table("news_entities")
    op.drop_table("news_evidence")

    op.drop_index("ix_news_events_kind", table_name="news_events")
    op.drop_column("news_events", "confidence")
    op.drop_column("news_events", "gist")
    op.drop_column("news_events", "triaged_at")
    op.drop_column("news_events", "kind")
    op.alter_column("news_events", "names", new_column_name="entities")
