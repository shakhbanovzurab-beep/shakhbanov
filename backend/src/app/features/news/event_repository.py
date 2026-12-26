"""Запросы к БД о событиях новостной машины: оценка, решения, черновики и публикации.

Пара к `repository.NewsRepository`, который отвечает за поток находок: у
находок и событий разный срок жизни и разные вопросы к ним.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.features.news.draft_models import NewsDraft, NewsPublication
from app.features.news.entity_models import NewsEntity, NewsEventEntity
from app.features.news.models import NewsDecisionLog, NewsEvent, NewsEvidence
from app.features.news.source_models import NewsSource, NewsSourceTrust
from app.shared.enums import NewsDraftState, NewsEventState


class EventRepository:
    """События, их оценка и решения по ним."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def events(
        self,
        *,
        hours: int = 48,
        limit: int = 200,
        now: datetime | None = None,
    ) -> list[NewsEvent]:
        """События окна: сначала подтверждённые многими, потом остальные."""
        since = (now or datetime.now(UTC)) - timedelta(hours=hours)
        stmt: Select[tuple[NewsEvent]] = (
            select(NewsEvent)
            .options(selectinload(NewsEvent.members))
            .where(NewsEvent.first_seen_at >= since)
            .order_by(
                NewsEvent.independent_orgs.desc(),
                NewsEvent.best_tier.asc(),
                NewsEvent.first_seen_at.desc(),
            )
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).unique().all())

    async def tracking(self, limit: int = 200, now: datetime | None = None) -> list[NewsEvent]:
        """События, которые ждут решения.

        Берутся отслеживаемые и отложенные: первые ещё не оценивались, вторые
        ждали подтверждений и срок ожидания мог выйти. Порядок — от самых
        подтверждённых, чтобы предел прогона тратился на то, что ближе к
        публикации.
        """
        moment = now or datetime.now(UTC)
        stmt: Select[tuple[NewsEvent]] = (
            select(NewsEvent)
            .options(selectinload(NewsEvent.members))
            .where(
                NewsEvent.state.in_((NewsEventState.TRACKING, NewsEventState.HELD)),
                NewsEvent.first_seen_at >= moment - timedelta(hours=settings.news_max_tracking_h),
                or_(NewsEvent.hold_until.is_(None), NewsEvent.hold_until <= moment),
            )
            .order_by(
                NewsEvent.independent_orgs.desc(),
                NewsEvent.best_tier.asc(),
                NewsEvent.first_seen_at.asc(),
            )
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).unique().all())

    async def related(self, event: NewsEvent, days: int = 30) -> int:
        """Сколько прошлых событий делят с этим хотя бы одного участника.

        Это и есть контекст: без единого связанного события статья получится
        пересказом, каким бы важным ни было происходящее.
        """
        mine = select(NewsEventEntity.entity_id).where(NewsEventEntity.event_id == event.id)
        since = datetime.now(UTC) - timedelta(days=days)
        stmt = (
            select(func.count(func.distinct(NewsEventEntity.event_id)))
            .join(NewsEvent, NewsEvent.id == NewsEventEntity.event_id)
            .where(
                NewsEventEntity.entity_id.in_(mine),
                NewsEventEntity.event_id != event.id,
                NewsEvent.first_seen_at >= since,
            )
        )
        return int(await self._session.scalar(stmt) or 0)

    async def related_titles(
        self,
        event: NewsEvent,
        days: int = 90,
        limit: int = 5,
    ) -> list[tuple[str, str]]:
        """Наши прошлые материалы по тем же участникам.

        Контекст, без которого статья будет пересказом: читателю важно не
        только что произошло, но и что этому предшествовало. Берутся события,
        которые мы решили писать, — чужие находки контекстом не считаются.
        """
        mine = select(NewsEventEntity.entity_id).where(NewsEventEntity.event_id == event.id)
        since = datetime.now(UTC) - timedelta(days=days)
        stmt = (
            select(NewsEvent.id, NewsEvent.title)
            .join(NewsEventEntity, NewsEventEntity.event_id == NewsEvent.id)
            .where(
                NewsEventEntity.entity_id.in_(mine),
                NewsEvent.id != event.id,
                NewsEvent.first_seen_at >= since,
                NewsEvent.state.in_(
                    (NewsEventState.READY, NewsEventState.PUBLISHED, NewsEventState.UPDATING),
                ),
            )
            .order_by(NewsEvent.first_seen_at.desc())
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).all()
        return [(str(event_id), title) for event_id, title in rows]

    async def velocity(self, topic: str | None, hours: int = 72) -> float:
        """Разгорается ли тема.

        Отношение числа находок за окно к предыдущему такому же окну. Ловит
        тему до того, как о ней напишут все: всплеск кандидатов случается
        раньше, чем появляется десятый материал.
        """
        if topic is None:
            return 0.0
        now = datetime.now(UTC)
        window = timedelta(hours=hours)
        counts: list[int] = []
        for start, end in ((now - window, now), (now - 2 * window, now - window)):
            stmt = (
                select(func.count())
                .select_from(NewsEvent)
                .where(
                    NewsEvent.topic == topic,
                    NewsEvent.first_seen_at >= start,
                    NewsEvent.first_seen_at < end,
                )
            )
            counts.append(int(await self._session.scalar(stmt) or 0))
        recent, prior = counts
        if recent <= prior:
            return 0.0
        return min((recent - prior) / max(prior, 1), 1.0)

    async def trust_of(self, event: NewsEvent) -> float:
        """Лучшее доверие среди тех, кто не перепечатка.

        Максимум, а не среднее: событие подтверждено настолько, насколько
        надёжен лучший из подтвердивших, и разбавлять его слабыми незачем.
        """
        ids = [
            member.candidate.source_id for member in event.members if member.role != "syndication"
        ]
        if not ids:
            return 0.0
        stmt = select(func.max(NewsSourceTrust.authority)).where(
            NewsSourceTrust.source_id.in_(ids),
            NewsSourceTrust.blacklisted_at.is_(None),
        )
        return float(await self._session.scalar(stmt) or 0.0)

    async def evidence_orgs(self, event: NewsEvent) -> int:
        """Сколько разных организаций дали текст в доказательную базу."""
        stmt = (
            select(func.count(func.distinct(NewsSource.org)))
            .select_from(NewsEvidence)
            .join(NewsSource, NewsSource.id == NewsEvidence.source_id)
            .where(NewsEvidence.event_id == event.id)
        )
        return int(await self._session.scalar(stmt) or 0)

    async def chosen_centroids(self, days: int = 30, limit: int = 500) -> list[list[float]]:
        """Центроиды событий, которые мы решили писать.

        Новизна меряется против **нашего** выхода, а не против чужого потока.
        Разница принципиальная: соседнее событие о той же компании — не повод
        молчать, а собственная статья недельной давности — повод.
        """
        since = datetime.now(UTC) - timedelta(days=days)
        stmt: Select[tuple[NewsEvent]] = (
            select(NewsEvent)
            .where(
                NewsEvent.state.in_(
                    (
                        NewsEventState.READY,
                        NewsEventState.WRITING,
                        NewsEventState.PUBLISHED,
                        NewsEventState.UPDATING,
                    ),
                ),
                NewsEvent.first_seen_at >= since,
                NewsEvent.centroid.is_not(None),
            )
            .order_by(NewsEvent.first_seen_at.desc())
            .limit(limit)
        )
        rows = (await self._session.scalars(stmt)).unique().all()
        return [row.centroid for row in rows if row.centroid]

    async def decisions(self, event_ids: Sequence[UUID]) -> dict[UUID, list[NewsDecisionLog]]:
        """Решения по событиям, новые сверху.

        Одним запросом на список, а не по запросу на событие: страница
        редакции показывает две сотни событий, и запрос на каждое превратил бы
        её в двести запросов.
        """
        if not event_ids:
            return {}
        stmt: Select[tuple[NewsDecisionLog]] = (
            select(NewsDecisionLog)
            .where(NewsDecisionLog.event_id.in_(event_ids))
            .order_by(NewsDecisionLog.created_at.desc())
        )
        found: dict[UUID, list[NewsDecisionLog]] = {}
        for row in (await self._session.scalars(stmt)).all():
            found.setdefault(row.event_id, []).append(row)
        return found

    async def evidence_counts(self, event_ids: Sequence[UUID]) -> dict[UUID, int]:
        """Сколько доказательств собрано по каждому событию."""
        if not event_ids:
            return {}
        stmt = (
            select(NewsEvidence.event_id, func.count())
            .where(NewsEvidence.event_id.in_(event_ids))
            .group_by(NewsEvidence.event_id)
        )
        return {row[0]: row[1] for row in (await self._session.execute(stmt)).all()}

    async def drafts(self, hours: int = 72, limit: int = 50) -> list[NewsDraft]:
        """Черновики окна вместе с версиями и утверждениями."""
        since = datetime.now(UTC) - timedelta(hours=hours)
        stmt: Select[tuple[NewsDraft]] = (
            select(NewsDraft)
            .options(
                selectinload(NewsDraft.locales),
                selectinload(NewsDraft.claims),
                selectinload(NewsDraft.event),
            )
            .where(NewsDraft.created_at >= since)
            .order_by(NewsDraft.created_at.desc())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).unique().all())

    async def publications(self, hours: int = 168, limit: int = 50) -> list[NewsPublication]:
        """Выпущенные материалы окна, новые сверху."""
        since = datetime.now(UTC) - timedelta(hours=hours)
        stmt: Select[tuple[NewsPublication]] = (
            select(NewsPublication)
            .where(NewsPublication.published_at >= since)
            .order_by(NewsPublication.published_at.desc())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).unique().all())

    async def published_count(self, hours: int = 24) -> int:
        """Сколько материалов выпущено за окно."""
        since = datetime.now(UTC) - timedelta(hours=hours)
        stmt = (
            select(func.count())
            .select_from(NewsPublication)
            .where(NewsPublication.published_at >= since)
        )
        return int(await self._session.scalar(stmt) or 0)

    async def draft_counts(self, hours: int = 24) -> tuple[int, int]:
        """Сколько черновиков за окно и сколько из них готовы."""
        since = datetime.now(UTC) - timedelta(hours=hours)
        stmt = (
            select(NewsDraft.state, func.count())
            .where(NewsDraft.created_at >= since)
            .group_by(NewsDraft.state)
        )
        found = (await self._session.execute(stmt)).all()
        rows: dict[NewsDraftState, int] = dict(found)  # type: ignore[arg-type]
        return sum(rows.values()), rows.get(NewsDraftState.READY, 0)

    async def actors_of(self, event_ids: Sequence[UUID]) -> dict[UUID, list[str]]:
        """Нормализованные участники событий, действующие впереди."""
        if not event_ids:
            return {}
        stmt = (
            select(NewsEventEntity.event_id, NewsEntity.name, NewsEventEntity.role)
            .join(NewsEntity, NewsEntity.id == NewsEventEntity.entity_id)
            .where(NewsEventEntity.event_id.in_(event_ids))
            .order_by(NewsEventEntity.role.asc(), NewsEntity.importance.desc())
        )
        found: dict[UUID, list[str]] = {}
        for event_id, name, _role in (await self._session.execute(stmt)).all():
            found.setdefault(event_id, []).append(name)
        return found
