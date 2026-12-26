"""Счётчики дашборда редакции: просмотры за окно, график, дочитывания и очереди дел."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.admin.schemas import ChartPoint, QueueItem
from app.features.comments.models import Comment
from app.features.events.models import BehaviorEvent
from app.features.leo.models import Feedback
from app.features.posts.models import Post, PostStats
from app.shared.enums import EventType, ModerationStatus, PostStatus


class DashboardMetrics:
    """Счётчики первого экрана админки: просмотры, график, дочитывания, очереди."""

    _session: AsyncSession

    async def _views_between(self, start: datetime, end: datetime) -> int:
        """Просмотры за интервал."""
        return (
            await self._session.scalar(
                select(func.count())
                .select_from(BehaviorEvent)
                .where(
                    BehaviorEvent.event_type == EventType.POST_VIEW,
                    BehaviorEvent.occurred_at >= start,
                    BehaviorEvent.occurred_at < end,
                ),
            )
        ) or 0

    async def _chart(self, days: int) -> list[ChartPoint]:
        """Просмотры по дням для графика."""
        since = datetime.now(UTC) - timedelta(days=days)
        rows = (
            await self._session.execute(
                select(
                    func.date_trunc("day", BehaviorEvent.occurred_at).label("day"),
                    func.count(),
                )
                .where(
                    BehaviorEvent.event_type == EventType.POST_VIEW,
                    BehaviorEvent.occurred_at >= since,
                )
                .group_by("day")
                .order_by("day"),
            )
        ).all()
        return [ChartPoint(day=row[0].date(), value=row[1]) for row in rows]

    async def _completion_rate(self) -> float:
        """Медианная дочитываемость по материалам."""
        value = await self._session.scalar(
            select(func.percentile_cont(0.5).within_group(PostStats.completion_rate)),
        )
        return float(value or 0.0)

    async def _pending_comments(self) -> int:
        """Сколько комментариев ждут премодерации."""
        return (
            await self._session.scalar(
                select(func.count())
                .select_from(Comment)
                .where(Comment.status.in_([ModerationStatus.PENDING, ModerationStatus.SPAM])),
            )
        ) or 0

    async def _open_complaints(self) -> int:
        """Нерассмотренные жалобы на ответы Leo."""
        return (
            await self._session.scalar(
                select(func.count())
                .select_from(Feedback)
                .where(Feedback.rating < 0, Feedback.is_resolved.is_(False)),
            )
        ) or 0

    async def _drafts_without_cover(self) -> int:
        """Черновики без обложки — частая причина плохого превью в соцсетях."""
        return (
            await self._session.scalar(
                select(func.count())
                .select_from(Post)
                .where(Post.status == PostStatus.DRAFT, Post.cover_url.is_(None)),
            )
        ) or 0

    async def _queue(self) -> list[QueueItem]:
        """Что требует внимания редакции прямо сейчас."""
        pending = await self._pending_comments()
        complaints = await self._open_complaints()
        drafts = await self._drafts_without_cover()
        return [
            QueueItem(
                text=f"{pending} комментариев ждут премодерации",
                meta="модерация",
                route="moderation",
                is_urgent=pending > 0,
            ),
            QueueItem(
                text=f"{complaints} жалоб на ответы Leo",
                meta="Leo",
                route="leo",
                is_urgent=complaints > 0,
            ),
            QueueItem(
                text=f"{drafts} черновиков без обложки",
                meta="статьи",
                route="posts",
            ),
        ]
