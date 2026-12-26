"""Новостная машина: реестр источников, ленты, кандидаты и события.

Этап наблюдения. Схема заводится под то, что делается сейчас — опрос лент,
сбор ссылок и складывание их в события, — а не под весь конвейер: колонки под
доказательства и черновики, заведённые заранее, простояли бы пустыми и успели
бы устареть к тому моменту, когда до них дойдёт дело.

Три решения, которые стоит объяснить здесь, а не в коде.

Организация отдельным полем. Подтверждение считается по организациям, а не по
доменам: пять изданий, перепечатавших агентство, — один голос, и без этого
поля проверка вырождается в подсчёт зеркал, то есть в самообман.

Доверие отдельной таблицей. Репутация издания меняется раз в год, поведение —
каждый прогон; в одной строке они заставляли бы переписывать справочник ради
счётчика.

Уникальность кандидата по отпечатку адреса, а не по адресу. Адрес новости
доходит до тысячи знаков, а B-дерево PostgreSQL берёт около 2700 байт на
запись — в UTF-8 это меньше тысячи символов кириллицы. Индекс по самому
адресу отказал бы на первой длинной ссылке.

Revision ID: 0030_news_discovery
Revises: 0029_post_audio
Create Date: 2026-09-14 21:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0030_news_discovery"
down_revision: str | Sequence[str] | None = "0029_post_audio"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"

_SOURCE_KINDS = ("official", "wire", "media", "research", "code", "regulator")
_FEED_KINDS = ("rss", "atom", "json", "api", "sitemap")
_CANDIDATE_STATES = ("new", "fetched", "filtered", "clustered", "rejected", "failed")
_EVENT_STATES = (
    "tracking",
    "ready",
    "writing",
    "published",
    "updating",
    "held",
    "rejected",
)


def _enum(values: tuple[str, ...], name: str) -> sa.Enum:
    """VARCHAR с проверкой значений — как везде в этой схеме."""
    return sa.Enum(*values, native_enum=False, length=32, name=name)


def upgrade() -> None:
    """Заводит реестр источников, ленты, кандидатов и события."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    _sources()
    _trust()
    _feeds()
    _candidates()
    _events()
    _members()
    _runs()


def _sources() -> None:
    """Реестр изданий: кто вообще имеет право быть услышанным."""
    op.create_table(
        "news_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("domain", sa.String(length=200), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("kind", _enum(_SOURCE_KINDS, "sourcekind"), nullable=False),
        sa.Column("tier", sa.SmallInteger(), nullable=False),
        sa.Column("org", sa.String(length=200), nullable=False),
        sa.Column("language", sa.String(length=8), nullable=False, server_default="en"),
        sa.Column(
            "topics",
            postgresql.ARRAY(sa.String(length=64)),
            nullable=False,
            server_default="{}",
        ),
        sa.Column("homepage", sa.String(length=500), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
    )
    op.create_index("ix_news_sources_created_at", "news_sources", ["created_at"])
    op.create_index("ix_news_sources_domain", "news_sources", ["domain"], unique=True)
    op.create_index("ix_news_sources_kind", "news_sources", ["kind"])
    op.create_index("ix_news_sources_tier", "news_sources", ["tier"])
    op.create_index("ix_news_sources_org", "news_sources", ["org"])


def _trust() -> None:
    """Поведение источника отдельно от его репутации."""
    op.create_table(
        "news_source_trust",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_sources.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("authority", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("accuracy", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("date_reliability", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("published_seen", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("confirmed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retractions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("blacklisted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("blacklist_reason", sa.Text(), nullable=True),
    )

    op.create_index(
        "ix_news_source_trust_created_at",
        "news_source_trust",
        ["created_at"],
    )


def _feeds() -> None:
    """Каналы обнаружения: лента, API или карта сайта."""
    op.create_table(
        "news_feeds",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", _enum(_FEED_KINDS, "feedkind"), nullable=False),
        sa.Column("url", sa.String(length=700), nullable=False),
        sa.Column("poll_interval_s", sa.Integer(), nullable=False, server_default="900"),
        sa.Column("path_prefix", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("etag", sa.String(length=300), nullable=True),
        sa.Column("modified_at", sa.String(length=100), nullable=True),
        sa.Column("last_polled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_item_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_streak", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
    )
    op.create_index("ix_news_feeds_created_at", "news_feeds", ["created_at"])
    op.create_index("ix_news_feeds_url", "news_feeds", ["url"])
    op.create_unique_constraint(
        "uq_news_feeds_url",
        "news_feeds",
        ["url", "path_prefix"],
    )
    op.create_index("ix_news_feeds_source_id", "news_feeds", ["source_id"])
    op.create_index("ix_news_feeds_enabled", "news_feeds", ["enabled"])
    op.create_index("ix_news_feeds_last_polled_at", "news_feeds", ["last_polled_at"])


def _candidates() -> None:
    """Найденные ссылки до всякой оценки."""
    op.create_table(
        "news_candidates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "feed_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_feeds.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("url", sa.String(length=1000), nullable=False),
        sa.Column("url_hash", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("language", sa.String(length=8), nullable=False, server_default="en"),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("text_hash", sa.String(length=64), nullable=False),
        sa.Column("state", _enum(_CANDIDATE_STATES, "newscandidatestate"), nullable=False),
        sa.Column("reject_reason", sa.String(length=120), nullable=True),
    )
    op.create_index("ix_news_candidates_created_at", "news_candidates", ["created_at"])
    op.create_index("ix_news_candidates_url_hash", "news_candidates", ["url_hash"], unique=True)
    op.create_index("ix_news_candidates_text_hash", "news_candidates", ["text_hash"])
    op.create_index("ix_news_candidates_feed_id", "news_candidates", ["feed_id"])
    op.create_index("ix_news_candidates_source_id", "news_candidates", ["source_id"])
    op.create_index("ix_news_candidates_state", "news_candidates", ["state"])
    op.create_index("ix_news_candidates_published_at", "news_candidates", ["published_at"])
    op.create_index("ix_news_candidates_first_seen_at", "news_candidates", ["first_seen_at"])
    op.create_index(
        "ix_news_candidates_state_seen",
        "news_candidates",
        ["state", "first_seen_at"],
    )


def _events() -> None:
    """События, о которых пишут, — а не статьи о них."""
    op.create_table(
        "news_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("topic", sa.String(length=64), nullable=True),
        sa.Column("state", _enum(_EVENT_STATES, "newseventstate"), nullable=False),
        sa.Column("event_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("corroborated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("independent_orgs", sa.SmallInteger(), nullable=False, server_default="1"),
        sa.Column("best_tier", sa.SmallInteger(), nullable=False, server_default="4"),
        sa.Column("has_official", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "entities",
            postgresql.ARRAY(sa.String(length=64)),
            nullable=False,
            server_default="{}",
        ),
        sa.Column("centroid", postgresql.JSONB(), nullable=True),
        sa.Column("members_count", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("score", postgresql.JSONB(), nullable=True),
        sa.Column("hold_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reject_reason", sa.String(length=120), nullable=True),
    )
    op.create_index("ix_news_events_created_at", "news_events", ["created_at"])
    op.create_index("ix_news_events_state", "news_events", ["state"])
    op.create_index("ix_news_events_topic", "news_events", ["topic"])
    op.create_index("ix_news_events_first_seen_at", "news_events", ["first_seen_at"])
    op.create_index("ix_news_events_hold_until", "news_events", ["hold_until"])
    op.create_index("ix_news_events_state_seen", "news_events", ["state", "first_seen_at"])


def _members() -> None:
    """Состав события и роль каждого кандидата в нём."""
    op.create_table(
        "news_event_members",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_events.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "candidate_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_candidates.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="corroborating"),
        sa.Column("similarity", sa.Float(), nullable=False, server_default="0"),
    )

    op.create_index(
        "ix_news_event_members_created_at",
        "news_event_members",
        ["created_at"],
    )
    op.create_index(
        "ix_news_event_members_candidate_id",
        "news_event_members",
        ["candidate_id"],
    )


def _runs() -> None:
    """След прогона: что сделал и во что обошёлся."""
    op.create_table(
        "news_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("stage", sa.String(length=40), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ok", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("stats", postgresql.JSONB(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
    )
    op.create_index("ix_news_runs_created_at", "news_runs", ["created_at"])
    op.create_index("ix_news_runs_stage", "news_runs", ["stage"])


def downgrade() -> None:
    """Сносит новостную машину целиком."""
    op.drop_table("news_runs")
    op.drop_table("news_event_members")
    op.drop_table("news_events")
    op.drop_table("news_candidates")
    op.drop_table("news_feeds")
    op.drop_table("news_source_trust")
    op.drop_table("news_sources")
