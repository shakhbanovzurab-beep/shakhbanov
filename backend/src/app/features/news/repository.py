"""Запросы к БД новостной машины: сервисы не собирают SQL руками.

Два репозитория, а не один. `NewsRepository` отвечает за поток находок: ленты,
опросы, кандидаты. `EventRepository` (`event_repository.py`) — за события и
всё, что их оценивает. Разделены они не ради размера: у находок и событий разный срок жизни и разные
вопросы к ним, и общий класс на два десятка методов перестаёт читаться как
единое целое.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Select, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.features.news.discovery import MAX_FAILURES, FeedItem, Poll, backoff
from app.features.news.filters import text_fingerprint, url_fingerprint
from app.features.news.models import NewsCandidate, NewsRun
from app.features.news.source_models import NewsFeed, NewsSource
from app.shared.enums import NewsCandidateState


class NewsRepository:
    """Чтение и запись состояния конвейера."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def due_feeds(self, limit: int = 200, now: datetime | None = None) -> list[NewsFeed]:
        """Ленты, которым пора.

        Срок считается от последнего опроса и растёт после провалов, поэтому
        сломанный источник сам уходит в хвост очереди, не занимая место
        живых.
        """
        moment = now or datetime.now(UTC)
        stmt: Select[tuple[NewsFeed]] = (
            select(NewsFeed)
            .options(selectinload(NewsFeed.source))
            .where(
                NewsFeed.enabled.is_(True),
                or_(
                    NewsFeed.last_polled_at.is_(None),
                    NewsFeed.last_polled_at
                    < moment - func.make_interval(0, 0, 0, 0, 0, 0, NewsFeed.poll_interval_s),
                ),
            )
            .order_by(NewsFeed.last_polled_at.asc().nulls_first())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).all())

    async def save_poll(self, feed: NewsFeed, result: Poll, now: datetime | None = None) -> None:
        """Записывает исход опроса в саму ленту.

        Условные заголовки сохраняются только при успехе: записав ETag после
        ошибки, мы сказали бы источнику «у нас всё это уже есть» и перестали
        бы получать тело вообще.
        """
        moment = now or datetime.now(UTC)
        feed.last_polled_at = moment
        if not result.ok:
            feed.failure_streak += 1
            feed.last_error = (result.error or "")[:500]
            if feed.failure_streak >= MAX_FAILURES:
                # Не удаляем: причина отключения должна остаться видимой.
                feed.enabled = False
            return

        feed.failure_streak = 0
        feed.last_error = None
        feed.etag = result.etag
        feed.modified_at = result.modified
        if result.items:
            feed.last_item_at = moment

    async def store(self, feed: NewsFeed, items: Sequence[FeedItem]) -> int:
        """Кладёт найденное и возвращает число впервые увиденных.

        Повторы приезжают на каждом опросе — лента отдаёт голову целиком, а не
        прирост, — поэтому конфликт по отпечатку адреса не ошибка, а норма и
        молча пропускается.
        """
        return await self._insert([(feed.source, feed.id, item) for item in items])

    async def store_found(self, found: Sequence[tuple[NewsSource, FeedItem]]) -> int:
        """Кладёт находки радара: источник известен по домену, ленты нет."""
        return await self._insert([(source, None, item) for source, item in found])

    async def _insert(self, found: Sequence[tuple[NewsSource, UUID | None, FeedItem]]) -> int:
        """Общая запись находок; возвращает число впервые увиденных."""
        if not found:
            return 0

        seen = datetime.now(UTC)
        # Ключ — отпечаток адреса: лента может отдать одну статью дважды под
        # разными метками, а PostgreSQL не разрешает задеть строку дважды в
        # одном INSERT ... ON CONFLICT.
        rows: dict[str, dict[str, Any]] = {}
        for source, feed_id, item in found:
            digest = url_fingerprint(item.url)
            rows[digest] = {
                "feed_id": feed_id,
                "source_id": source.id,
                "url": item.url,
                "url_hash": digest,
                "title": item.title,
                "summary": item.summary,
                "language": source.language,
                "published_at": item.published_at,
                "first_seen_at": seen,
                "text_hash": text_fingerprint(item.text),
                "state": NewsCandidateState.NEW,
            }

        stmt = (
            insert(NewsCandidate)
            .values(list(rows.values()))
            .on_conflict_do_nothing(index_elements=["url_hash"])
            .returning(NewsCandidate.id)
        )
        return len((await self._session.scalars(stmt)).all())

    async def window(
        self,
        *,
        hours: int = 48,
        states: Sequence[NewsCandidateState] = (NewsCandidateState.NEW,),
        limit: int = 2000,
        now: datetime | None = None,
    ) -> list[NewsCandidate]:
        """Кандидаты за окно кластеризации.

        Окно, а не вся история: одинаковый заголовок через год — это другая
        новость, и сравнивать с ним незачем.
        """
        since = (now or datetime.now(UTC)) - timedelta(hours=hours)
        stmt: Select[tuple[NewsCandidate]] = (
            select(NewsCandidate)
            .options(selectinload(NewsCandidate.source))
            .where(NewsCandidate.first_seen_at >= since, NewsCandidate.state.in_(states))
            .order_by(NewsCandidate.first_seen_at.desc())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).all())

    async def by_text_hash(self, digest: str, exclude: UUID | None = None) -> list[NewsCandidate]:
        """Кандидаты с тем же отпечатком текста — дословные перепечатки."""
        stmt: Select[tuple[NewsCandidate]] = select(NewsCandidate).where(
            NewsCandidate.text_hash == digest,
        )
        if exclude is not None:
            stmt = stmt.where(NewsCandidate.id != exclude)
        return list((await self._session.scalars(stmt)).all())

    async def sources(self) -> list[NewsSource]:
        """Реестр источников целиком: он маленький и нужен весь сразу."""
        stmt: Select[tuple[NewsSource]] = select(NewsSource).order_by(
            NewsSource.tier.asc(),
            NewsSource.name.asc(),
        )
        return list((await self._session.scalars(stmt)).unique().all())

    async def feeds(self) -> list[NewsFeed]:
        """Все каналы обнаружения вместе с источниками."""
        stmt: Select[tuple[NewsFeed]] = (
            select(NewsFeed)
            .options(selectinload(NewsFeed.source))
            .order_by(NewsFeed.enabled.desc(), NewsFeed.last_polled_at.asc().nulls_first())
        )
        return list((await self._session.scalars(stmt)).all())

    async def last_run(self, stage: str = "discovery") -> NewsRun | None:
        """Последний прогон этапа: по нему видно, жива ли машина."""
        stmt: Select[tuple[NewsRun]] = (
            select(NewsRun)
            .where(NewsRun.stage == stage)
            .order_by(NewsRun.started_at.desc())
            .limit(1)
        )
        return (await self._session.scalars(stmt)).first()

    async def counts(self, hours: int = 24, now: datetime | None = None) -> dict[str, int]:
        """Сколько кандидатов в каком состоянии за сутки — для наблюдения."""
        since = (now or datetime.now(UTC)) - timedelta(hours=hours)
        stmt = (
            select(NewsCandidate.state, func.count())
            .where(NewsCandidate.first_seen_at >= since)
            .group_by(NewsCandidate.state)
        )
        return {state.value: count for state, count in (await self._session.execute(stmt)).all()}


def next_poll_at(feed: NewsFeed, now: datetime | None = None) -> datetime:
    """Когда ленту опросят в следующий раз — для страницы наблюдения."""
    base = feed.last_polled_at or (now or datetime.now(UTC))
    return base + backoff(feed.failure_streak, feed.poll_interval_s)
