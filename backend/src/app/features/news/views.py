"""Сборка того, что показывается в админке.

Отдельно от репозитория: он отвечает на вопросы к базе, а здесь из ответов
собирается картина, и считается то, что незачем хранить, — свежесть и тема.
Считать их на лету дешевле, чем поддерживать в актуальном виде колонку,
которая устаревает каждую минуту просто от хода времени.
"""

import collections
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.cluster_events import independence
from app.features.news.draft_models import NewsDraft
from app.features.news.event_repository import EventRepository
from app.features.news.filters import freshness, topic_of
from app.features.news.models import NewsCandidate, NewsDecisionLog, NewsEvent
from app.features.news.repository import NewsRepository, next_poll_at
from app.features.news.schemas import (
    CandidateRow,
    ClaimRow,
    DecisionRow,
    DiscoveryStatus,
    DraftLocaleRow,
    DraftRow,
    EventRow,
    FeedRow,
    MemberRow,
    PublicationRow,
    SourceRow,
)
from app.features.news.source_models import NewsFeed, NewsSource
from app.shared.enums import NewsCandidateState


def _source_row(source: NewsSource) -> SourceRow:
    """Источник вместе с его доверием."""
    return SourceRow(
        id=source.id,
        domain=source.domain,
        name=source.name,
        kind=source.kind,
        tier=source.tier,
        org=source.org,
        topics=list(source.topics),
        authority=source.trust.authority,
        trust=source.trust.score,
        blacklisted=source.trust.blacklisted_at is not None,
    )


def _feed_row(feed: NewsFeed) -> FeedRow:
    """Канал вместе с его самочувствием."""
    return FeedRow(
        id=feed.id,
        source=feed.source.name,
        kind=feed.kind,
        url=feed.url,
        enabled=feed.enabled,
        poll_interval_s=feed.poll_interval_s,
        last_polled_at=feed.last_polled_at,
        last_item_at=feed.last_item_at,
        next_poll_at=next_poll_at(feed),
        failure_streak=feed.failure_streak,
        last_error=feed.last_error,
    )


def _candidate_row(candidate: NewsCandidate, now: datetime) -> CandidateRow:
    """Кандидат с посчитанными темой и свежестью."""
    text = f"{candidate.title} {candidate.summary or ''}"
    return CandidateRow(
        id=candidate.id,
        url=candidate.url,
        title=candidate.title,
        summary=candidate.summary,
        source=candidate.source.name,
        org=candidate.source.org,
        tier=candidate.source.tier,
        topic=topic_of(text),
        published_at=candidate.published_at,
        first_seen_at=candidate.first_seen_at,
        freshness=freshness(candidate.published_at or candidate.first_seen_at, now),
        state=candidate.state,
    )


@dataclass(frozen=True, slots=True)
class _Tally:
    """Счётчики сводки, посчитанные за один проход по событиям."""

    corroborated: int
    by_decision: dict[str, int]
    by_kind: dict[str, int]


def _decision_row(log: NewsDecisionLog) -> DecisionRow:
    """Решение и снимок оценки, по которому оно принято."""
    return DecisionRow(
        decision=log.decision,
        reason=log.reason,
        actor=log.actor,
        created_at=log.created_at,
        score=dict(log.score_snapshot),
    )


def _event_row(
    event: NewsEvent,
    *,
    decisions: list[NewsDecisionLog],
    evidence: int,
    actors: list[str],
) -> EventRow:
    """Событие вместе с голосами, составом и решениями."""
    return EventRow(
        id=event.id,
        title=event.title,
        topic=event.topic,
        state=event.state,
        event_at=event.event_at,
        first_seen_at=event.first_seen_at,
        corroborated_at=event.corroborated_at,
        independent_orgs=event.independent_orgs,
        best_tier=event.best_tier,
        has_official=event.has_official,
        kind=event.kind,
        gist=event.gist,
        confidence=event.confidence,
        score=dict(event.score) if event.score else None,
        hold_until=event.hold_until,
        reject_reason=event.reject_reason,
        evidence=evidence,
        names=list(event.names),
        actors=actors,
        voices=dict(independence(event)),
        members=[
            MemberRow(
                title=member.candidate.title,
                url=member.candidate.url,
                source=member.candidate.source.name,
                org=member.candidate.source.org,
                tier=member.candidate.source.tier,
                role=member.role,
                published_at=member.candidate.published_at,
            )
            for member in event.members
        ],
        decisions=[_decision_row(log) for log in decisions],
    )


def _draft_row(draft: NewsDraft) -> DraftRow:
    """Черновик со всеми версиями и утверждениями."""
    return DraftRow(
        id=draft.id,
        event_id=draft.event_id,
        event_title=draft.event.title,
        version=draft.version,
        state=draft.state,
        model=draft.model,
        prompt_version=draft.prompt_version,
        rounds=draft.rounds,
        quality=dict(draft.quality) if draft.quality else None,
        failure=draft.failure,
        created_at=draft.created_at,
        locales=[
            DraftLocaleRow(
                locale=item.locale,
                title=item.title,
                slug=item.slug,
                lead=item.lead,
                body_md=item.body_md,
                seo=dict(item.seo) if item.seo else None,
                similarity_to_source=item.similarity_to_source,
                readability=item.readability,
                file_path=item.file_path,
            )
            for item in draft.locales
        ],
        claims=[
            ClaimRow(kind=item.kind, text=item.text, status=item.status, note=item.note)
            for item in draft.claims
        ],
    )


class NewsView:
    """Чтение состояния машины для человека."""

    def __init__(self, session: AsyncSession) -> None:
        self._repo = NewsRepository(session)
        self._events = EventRepository(session)

    async def sources(self) -> list[SourceRow]:
        """Реестр источников целиком."""
        return [_source_row(source) for source in await self._repo.sources()]

    async def feeds(self) -> list[FeedRow]:
        """Каналы обнаружения: отключённые в конце, самые заждавшиеся сверху."""
        return [_feed_row(feed) for feed in await self._repo.feeds()]

    async def candidates(self, hours: int = 24, limit: int = 200) -> list[CandidateRow]:
        """Найденное за окно, новое сверху."""
        now = datetime.now(UTC)
        rows = await self._repo.window(
            hours=hours,
            states=tuple(NewsCandidateState),
            limit=limit,
        )
        return [_candidate_row(row, now) for row in rows]

    async def events(self, hours: int = 48, limit: int = 200) -> list[EventRow]:
        """События окна вместе с решениями по ним."""
        events = await self._events.events(hours=hours, limit=limit)
        ids = [event.id for event in events]
        decisions = await self._events.decisions(ids)
        evidence = await self._events.evidence_counts(ids)
        actors = await self._events.actors_of(ids)
        return [
            _event_row(
                event,
                decisions=decisions.get(event.id, []),
                evidence=evidence.get(event.id, 0),
                actors=actors.get(event.id, []),
            )
            for event in events
        ]

    @staticmethod
    def _tally(events: list[NewsEvent], decided: dict[UUID, list[NewsDecisionLog]]) -> _Tally:
        """Счётчики по событиям: решения и рода.

        Берётся последнее решение по каждому событию, а не все: история
        решений нужна на карточке события, а в сводке важно нынешнее
        положение дел.
        """
        return _Tally(
            corroborated=sum(1 for event in events if event.independent_orgs > 1),
            by_decision=dict(
                collections.Counter(
                    logs[0].decision.value for logs in decided.values() if logs
                ).most_common(),
            ),
            by_kind=dict(
                collections.Counter(
                    event.kind.value for event in events if event.kind is not None
                ).most_common(),
            ),
        )

    async def drafts(self, hours: int = 72, limit: int = 50) -> list[DraftRow]:
        """Написанное: то, на что человек смотрит, решая, готова ли машина."""
        return [_draft_row(item) for item in await self._events.drafts(hours=hours, limit=limit)]

    async def publications(self, hours: int = 168, limit: int = 50) -> list[PublicationRow]:
        """Что машина выпустила — и не отозвано ли что-нибудь."""
        rows = await self._events.publications(hours=hours, limit=limit)
        return [
            PublicationRow(
                event_id=row.event_id,
                post_id=row.post_id,
                ru_path=row.ru_path,
                en_path=row.en_path,
                commit_sha=row.commit_sha,
                published_at=row.published_at,
                revisions=row.revisions,
                retracted_at=row.retracted_at,
                retraction_reason=row.retraction_reason,
            )
            for row in rows
        ]

    async def status(self) -> DiscoveryStatus:
        """Сводка по машине: жива ли, что видит и что решает."""
        sources = await self._repo.sources()
        feeds = await self._repo.feeds()
        run = await self._repo.last_run()
        window = await self._repo.window(hours=24, states=tuple(NewsCandidateState), limit=5000)
        events = await self._events.events(hours=24, limit=5000)
        tally = self._tally(events, await self._events.decisions([event.id for event in events]))
        drafts, ready = await self._events.draft_counts()
        published = await self._events.published_count()

        topics = collections.Counter(
            topic_of(f"{row.title} {row.summary or ''}") or "—" for row in window
        )
        return DiscoveryStatus(
            sources=len(sources),
            feeds=len(feeds),
            feeds_broken=sum(1 for feed in feeds if not feed.enabled),
            candidates_24h=len(window),
            by_state=await self._repo.counts(),
            by_topic=dict(topics.most_common()),
            events_24h=len(events),
            events_corroborated=tally.corroborated,
            by_decision=tally.by_decision,
            by_kind=tally.by_kind,
            drafts_24h=drafts,
            drafts_ready=ready,
            published_24h=published,
            last_run_at=run.started_at if run else None,
            last_run_ok=run.ok if run else None,
            last_run_stats=run.stats if run else None,
        )
