"""Схемы новостной машины: то, что видно снаружи.

Этап наблюдения — чтение и только чтение. Заводить и править источники через
API незачем: реестр это редакционное решение, и живёт оно в миграции, где
видно в истории, кто и с каким доверием в него попал.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.shared.enums import (
    FeedKind,
    Locale,
    NewsCandidateState,
    NewsClaimKind,
    NewsClaimStatus,
    NewsDecision,
    NewsDraftState,
    NewsEventKind,
    NewsEventState,
    SourceKind,
)


class SourceRow(BaseModel):
    """Источник в реестре вместе с его доверием."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    domain: str
    name: str
    kind: SourceKind
    tier: int
    org: str
    topics: list[str]
    authority: float
    trust: float
    blacklisted: bool


class FeedRow(BaseModel):
    """Канал обнаружения и его самочувствие."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source: str
    kind: FeedKind
    url: str
    enabled: bool
    poll_interval_s: int
    last_polled_at: datetime | None
    last_item_at: datetime | None
    next_poll_at: datetime
    failure_streak: int
    last_error: str | None


class CandidateRow(BaseModel):
    """Найденная ссылка в том виде, в каком её стоит рассматривать."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    url: str
    title: str
    summary: str | None
    source: str
    org: str
    tier: int
    topic: str | None
    published_at: datetime | None
    first_seen_at: datetime
    freshness: float = Field(ge=0.0, le=1.0)
    state: NewsCandidateState


class MemberRow(BaseModel):
    """Участник события и его роль в нём."""

    model_config = ConfigDict(from_attributes=True)

    title: str
    url: str
    source: str
    org: str
    tier: int
    role: str
    published_at: datetime | None


class DecisionRow(BaseModel):
    """Решение по событию и снимок оценки, по которому оно принято."""

    model_config = ConfigDict(from_attributes=True)

    decision: NewsDecision
    reason: str
    actor: str
    created_at: datetime
    score: dict[str, object]


class EventRow(BaseModel):
    """Событие со всеми, кто о нём сказал.

    Голоса считаются по организациям, а не по изданиям: пять зеркал одного
    агентства — одно подтверждение, и видеть это нужно сразу, иначе картина
    независимости оказывается втрое оптимистичнее правды.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    topic: str | None
    state: NewsEventState
    event_at: datetime | None
    first_seen_at: datetime
    corroborated_at: datetime | None
    independent_orgs: int
    best_tier: int
    has_official: bool
    kind: NewsEventKind | None
    gist: str | None
    confidence: float
    score: dict[str, object] | None
    hold_until: datetime | None
    reject_reason: str | None
    evidence: int
    names: list[str]
    actors: list[str]
    voices: dict[str, int]
    members: list[MemberRow]
    decisions: list[DecisionRow]


class ClaimRow(BaseModel):
    """Утверждение статьи и чем оно подтверждено."""

    model_config = ConfigDict(from_attributes=True)

    kind: NewsClaimKind
    text: str
    status: NewsClaimStatus
    note: str | None


class DraftLocaleRow(BaseModel):
    """Языковая версия черновика."""

    model_config = ConfigDict(from_attributes=True)

    locale: Locale
    title: str
    slug: str
    lead: str
    body_md: str
    seo: dict[str, object] | None
    similarity_to_source: float
    readability: float
    file_path: str | None


class DraftRow(BaseModel):
    """Черновик события со всем, что о нём известно.

    Утверждения показываются вместе с текстом не для полноты: вопрос «на чём
    держится эта фраза» задают и к вышедшей статье, а не только к
    забракованной.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_id: UUID
    event_title: str
    version: int
    state: NewsDraftState
    model: str
    prompt_version: str
    rounds: int
    quality: dict[str, object] | None
    failure: str | None
    created_at: datetime
    locales: list[DraftLocaleRow]
    claims: list[ClaimRow]


class PublicationRow(BaseModel):
    """Выпущенный материал и его судьба."""

    model_config = ConfigDict(from_attributes=True)

    event_id: UUID
    post_id: UUID | None
    ru_path: str
    en_path: str | None
    commit_sha: str | None
    published_at: datetime
    revisions: int
    retracted_at: datetime | None
    retraction_reason: str | None


class Intervention(BaseModel):
    """Причина ручного вмешательства.

    Обязательна и не пустая: через месяц вопрос «почему эта новость не вышла»
    задают одинаково и к машинному отказу, и к человеческому.
    """

    reason: str = Field(min_length=3, max_length=1000)


class DiscoveryStatus(BaseModel):
    """Сводка: работает ли машина и что она видит.

    Отвечает на единственный вопрос этапа наблюдения — есть ли поток и похож
    ли он на новости. Без такой страницы ответ пришлось бы искать в журналах
    процесса, то есть не искать вовсе.
    """

    sources: int
    feeds: int
    feeds_broken: int
    candidates_24h: int
    by_state: dict[str, int]
    by_topic: dict[str, int]
    events_24h: int
    events_corroborated: int
    by_decision: dict[str, int]
    by_kind: dict[str, int]
    drafts_24h: int
    drafts_ready: int
    published_24h: int
    last_run_at: datetime | None
    last_run_ok: bool | None
    last_run_stats: dict[str, object] | None
