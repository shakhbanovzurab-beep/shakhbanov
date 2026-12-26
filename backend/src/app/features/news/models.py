"""Состояние новостной машины: кто говорит, что нашлось и во что сложилось.

Этап наблюдения: здесь только то, без чего нельзя увидеть поток новостей и
понять, как он кластеризуется. Доказательства, утверждения и черновики
появятся, когда станет ясно, что отбирать.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    Boolean,
    Float,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.features.news.draft_models import NewsDraft, NewsPublication
from app.features.news.entity_models import NewsEventEntity
from app.features.news.source_models import NewsSource
from app.shared.enums import NewsCandidateState, NewsDecision, NewsEventKind, NewsEventState


class NewsCandidate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Найденная ссылка до всякой оценки."""

    __tablename__ = "news_candidates"
    __table_args__ = (Index("ix_news_candidates_state_seen", "state", "first_seen_at"),)

    #: Лента, из которой пришла находка. Пусто — нашёл поисковый радар:
    #: ленты у него нет, источник определён по домену (`radar.py`).
    feed_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("news_feeds.id", ondelete="CASCADE"),
        index=True,
        default=None,
    )
    source_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_sources.id", ondelete="CASCADE"),
        index=True,
    )

    #: Адрес после канонизации — без меток кампаний и якорей.
    url: Mapped[str] = mapped_column(String(1000))
    #: Отпечаток адреса: уникальность держится на нём, а не на самом адресе,
    #: потому что тысячезначный индекс PostgreSQL не построит.
    url_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)

    title: Mapped[str] = mapped_column(String(500))
    summary: Mapped[str | None] = mapped_column(Text, default=None)
    language: Mapped[str] = mapped_column(String(8), default="en")

    #: Что говорит лента.
    published_at: Mapped[datetime | None] = mapped_column(default=None, index=True)
    #: Когда это увидели мы. Никогда не пусто — в отличие от предыдущего.
    first_seen_at: Mapped[datetime] = mapped_column(index=True)

    #: Отпечаток набора слов заголовка и лида. Дословная перепечатка совпадает
    #: по нему буквально и ловится индексом; близкая — сравнением на близость
    #: перебором в пределах окна, и в базу это не выносится: в сутки выходит
    #: несколько сотен сравнений над множествами слов.
    text_hash: Mapped[str] = mapped_column(String(64), index=True)

    state: Mapped[NewsCandidateState] = mapped_column(
        default=NewsCandidateState.NEW,
        index=True,
    )
    reject_reason: Mapped[str | None] = mapped_column(String(120), default=None)

    source: Mapped[NewsSource] = relationship(lazy="joined")


class NewsEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Событие, о котором пишут, — а не статья о нём.

    Одно событие даёт одну публикацию. Развитие истории — это правка той же
    статьи, а не вторая: две конкурирующие страницы об одном событии хуже
    для читателя и слабее в выдаче.
    """

    __tablename__ = "news_events"
    __table_args__ = (Index("ix_news_events_state_seen", "state", "first_seen_at"),)

    title: Mapped[str] = mapped_column(String(500))
    topic: Mapped[str | None] = mapped_column(String(64), default=None, index=True)
    state: Mapped[NewsEventState] = mapped_column(
        default=NewsEventState.TRACKING,
        index=True,
    )

    #: Когда произошло само событие — в отличие от того, когда о нём написали.
    event_at: Mapped[datetime | None] = mapped_column(default=None)
    first_seen_at: Mapped[datetime] = mapped_column(index=True)
    #: Когда появилось независимое подтверждение; пусто, пока его нет.
    corroborated_at: Mapped[datetime | None] = mapped_column(default=None)

    #: Организаций, а не доменов: пять зеркал одного агентства — одно
    #: подтверждение. Наивный подсчёт здесь даёт ложную уверенность.
    independent_orgs: Mapped[int] = mapped_column(SmallInteger, default=1)
    best_tier: Mapped[int] = mapped_column(SmallInteger, default=4)
    has_official: Mapped[bool] = mapped_column(Boolean, default=False)

    #: Имена участников события как они есть в тексте: по ним решается, то же
    #: это событие или другое. Хранятся строками, а не ссылками на реестр:
    #: слияние происходит раньше, чем имена нормализуются, и ждать реестр
    #: значило бы не слить событие из-за незнакомого стартапа.
    names: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list)

    #: Центроид кластера. Хранится здесь, чтобы слияние не ходило в Qdrant за
    #: тем, что уже известно.
    centroid: Mapped[list[float] | None] = mapped_column(JSONB, default=None)
    members_count: Mapped[int] = mapped_column(SmallInteger, default=0)

    #: Род события: решает форму статьи и вес новости. Пусто, пока событие не
    #: прошло триаж.
    kind: Mapped[NewsEventKind | None] = mapped_column(default=None, index=True)
    triaged_at: Mapped[datetime | None] = mapped_column(default=None)
    #: Одной фразой, зачем это читать. Пишет дешёвая модель на триаже; в
    #: статью не идёт — служит человеку в списке событий.
    gist: Mapped[str | None] = mapped_column(String(400), default=None)

    #: Насколько мы уверены, что событие произошло так, как описано. Считается
    #: по подтверждениям и доверию источников, а не моделью: уверенность —
    #: это про то, кто это сказал, а не про то, как складно написано.
    confidence: Mapped[float] = mapped_column(Float, default=0.0)

    #: Разбор оценки целиком: по нему решение читается, а не пересчитывается.
    score: Mapped[dict[str, object] | None] = mapped_column(JSONB, default=None)
    hold_until: Mapped[datetime | None] = mapped_column(default=None, index=True)
    reject_reason: Mapped[str | None] = mapped_column(String(120), default=None)

    members: Mapped[list["NewsEventMember"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
    )
    evidence: Mapped[list["NewsEvidence"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
    )
    entities: Mapped[list["NewsEventEntity"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
    )
    drafts: Mapped[list["NewsDraft"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
    )
    publication: Mapped["NewsPublication | None"] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        uselist=False,
    )


class NewsEventMember(TimestampMixin, Base):
    """Кандидат в составе события и его роль в нём."""

    __tablename__ = "news_event_members"
    # Составной ключ индексирует только первую колонку. Обратный вопрос — «в
    # каких событиях состоит этот кандидат» — задаётся при слиянии событий,
    # и без своего индекса он читал бы таблицу целиком.
    __table_args__ = (Index("ix_news_event_members_candidate_id", "candidate_id"),)

    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_events.id", ondelete="CASCADE"),
        primary_key=True,
    )
    candidate_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_candidates.id", ondelete="CASCADE"),
        primary_key=True,
    )
    #: `primary` — первоисточник, `corroborating` — независимое подтверждение,
    #: `syndication` — перепечатка, которая подтверждением не считается.
    role: Mapped[str] = mapped_column(String(20), default="corroborating")
    similarity: Mapped[float] = mapped_column(Float, default=0.0)

    event: Mapped[NewsEvent] = relationship(back_populates="members")
    candidate: Mapped[NewsCandidate] = relationship(lazy="joined")


class NewsRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Прогон конвейера: что сделал и во что обошёлся."""

    __tablename__ = "news_runs"

    stage: Mapped[str] = mapped_column(String(40), index=True)
    started_at: Mapped[datetime] = mapped_column()
    finished_at: Mapped[datetime | None] = mapped_column(default=None)
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    stats: Mapped[dict[str, object] | None] = mapped_column(JSONB, default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)


class NewsEvidence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """То, на что можно сослаться.

    Отдельно от кандидата, потому что это разные вещи по сроку жизни и по
    смыслу. Кандидат — найденная ссылка, и её текст нужен ровно чтобы решить,
    интересно ли. Доказательство — сохранённый текст страницы на момент
    чтения, и он обязан пережить правку оригинала: издание меняет статью молча,
    а сослаться мы должны на то, что видели.
    """

    __tablename__ = "news_evidence"
    __table_args__ = (UniqueConstraint("event_id", "url_hash"),)

    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_events.id", ondelete="CASCADE"),
        index=True,
    )
    source_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_sources.id", ondelete="CASCADE"),
        index=True,
    )
    candidate_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("news_candidates.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )

    url: Mapped[str] = mapped_column(String(1000))
    url_hash: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(500))
    #: Очищенный текст страницы. Ограничен сверху при извлечении: всё, что
    #: длиннее, почти наверняка не статья, а слипшаяся лента материалов.
    text: Mapped[str] = mapped_column(Text)
    #: Отпечаток текста: по нему видно, что издание правило статью после нас.
    content_hash: Mapped[str] = mapped_column(String(64))

    tier: Mapped[int] = mapped_column(SmallInteger)
    published_at: Mapped[datetime | None] = mapped_column(default=None)
    fetched_at: Mapped[datetime] = mapped_column()

    event: Mapped[NewsEvent] = relationship(back_populates="evidence")
    source: Mapped[NewsSource] = relationship(lazy="joined")


class NewsDecisionLog(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Почему поступили так. Таблица только на запись.

    Ответ на вопрос «почему эта новость не вышла» обязан существовать через
    месяц — и обязан быть ответом по числам, а не пересказом по памяти.
    Поэтому рядом с решением лежит снимок всей оценки целиком.
    """

    __tablename__ = "news_decisions"
    __table_args__ = (Index("ix_news_decisions_event_made", "event_id", "created_at"),)

    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_events.id", ondelete="CASCADE"),
        index=True,
    )
    decision: Mapped[NewsDecision] = mapped_column(index=True)
    reason: Mapped[str] = mapped_column(String(200))
    score_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB)
    #: `machine` либо идентификатор человека: решение руками тоже решение, и
    #: отличать их нужно, иначе метрика качества машины считает чужие заслуги.
    actor: Mapped[str] = mapped_column(String(64), default="machine")


__all__ = [
    "NewsCandidate",
    "NewsDecisionLog",
    "NewsEvent",
    "NewsEventMember",
    "NewsEvidence",
    "NewsRun",
]
