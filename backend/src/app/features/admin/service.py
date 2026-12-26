"""Агрегаты для админки."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.admin.dashboard import DashboardMetrics
from app.features.admin.schemas import (
    DashboardRead,
    HealthMetric,
    Kpi,
    PostCounters,
    PostRow,
    TopPost,
)
from app.features.events.models import BehaviorEvent
from app.features.newsletter.models import Subscriber
from app.features.posts.models import Post, PostStats, PostTranslation
from app.features.recsys.models import RecommendationLog
from app.features.recsys.schemas import QualityMetrics
from app.shared.enums import EventType, Locale, PostStatus

WINDOW_DAYS = 14
# Изменение меньше половины процента считаем шумом, а не трендом.
TREND_EPSILON = 0.5
TOP_POSTS_LIMIT = 5
CTR_POSITIONS = 4


def _delta(current: float, previous: float) -> tuple[str, str]:
    """Относительное изменение и его направление."""
    if previous <= 0:
        return ("+100%", "up") if current > 0 else ("0%", "flat")
    change = (current - previous) / previous * 100
    sign = "+" if change >= 0 else "−"
    if change > TREND_EPSILON:
        trend = "up"
    elif change < -TREND_EPSILON:
        trend = "down"
    else:
        trend = "flat"
    return f"{sign}{abs(change):.1f}%", trend


class AdminService(DashboardMetrics):
    """Считает то, что видит редакция на дашборде."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _kpis(self) -> list[Kpi]:
        """Четыре плитки верхнего ряда дашборда."""
        now = datetime.now(UTC)
        window = timedelta(days=WINDOW_DAYS)
        views_now = await self._views_between(now - window, now)
        views_before = await self._views_between(now - window * 2, now - window)
        views_delta, views_trend = _delta(views_now, views_before)

        completion = await self._completion_rate()
        subscribers = (
            await self._session.scalar(
                select(func.count())
                .select_from(Subscriber)
                .where(Subscriber.is_confirmed.is_(True), Subscriber.unsubscribed_at.is_(None)),
            )
        ) or 0
        quality = await self.recommendation_quality()

        return [
            Kpi(
                key="views",
                label="Просмотры",
                value=f"{views_now:,}".replace(",", " "),
                delta=views_delta,
                note=f"к прошлым {WINDOW_DAYS} дням",
                trend=views_trend,
            ),
            Kpi(
                key="completion",
                label="Дочитываемость",
                value=f"{completion:.1%}",
                delta="—",
                note="медиана по материалам",
                trend="flat",
            ),
            Kpi(
                key="subscribers",
                label="Подписка на письмо",
                value=f"{subscribers:,}".replace(",", " "),
                delta="—",
                note="подтверждённых адресов",
                trend="flat",
            ),
            Kpi(
                key="rec_ctr",
                label="CTR рекомендаций",
                value=f"{quality.ctr_at_4:.1%}",
                delta="—",
                note=f"за {quality.window_days} дней",
                trend="flat",
            ),
        ]

    async def dashboard(self) -> DashboardRead:
        """Собирает главный экран админки."""
        return DashboardRead(
            kpis=await self._kpis(),
            chart=await self._chart(WINDOW_DAYS * 2),
            health=await self.health(),
            queue=await self._queue(),
            top_posts=await self.top_posts(),
        )

    async def health(self) -> list[HealthMetric]:
        """Показатели здоровья, считаемые по данным приложения."""
        indexable = (
            await self._session.scalar(
                select(func.count())
                .select_from(Post)
                .where(Post.status == PostStatus.PUBLISHED, Post.is_indexable.is_(True)),
            )
        ) or 0
        published = (
            await self._session.scalar(
                select(func.count()).select_from(Post).where(Post.status == PostStatus.PUBLISHED),
            )
        ) or 0
        mobile = (
            await self._session.scalar(
                select(func.count())
                .select_from(BehaviorEvent)
                .where(BehaviorEvent.device_type == "mobile"),
            )
        ) or 0
        total_events = (
            await self._session.scalar(select(func.count()).select_from(BehaviorEvent))
        ) or 1

        return [
            HealthMetric(
                label="Индексируемых материалов",
                value=f"{indexable} / {published}",
                ratio=indexable / published if published else 0.0,
            ),
            HealthMetric(
                label="Доля мобильных",
                value=f"{mobile / total_events:.0%}",
                ratio=mobile / total_events,
            ),
        ]

    async def top_posts(self, limit: int = TOP_POSTS_LIMIT) -> list[TopPost]:
        """Самые читаемые материалы."""
        rows = (
            await self._session.execute(
                select(Post, PostTranslation.title, PostStats)
                .join(PostStats, PostStats.post_id == Post.id)
                .join(
                    PostTranslation,
                    (PostTranslation.post_id == Post.id) & (PostTranslation.locale == Locale.RU),
                )
                .where(Post.status == PostStatus.PUBLISHED)
                .order_by(PostStats.views.desc())
                .limit(limit),
            )
        ).all()
        return [
            TopPost(
                position=index + 1,
                title=title,
                slug=post.slug,
                views=stats.views,
                completion_rate=stats.completion_rate,
            )
            for index, (post, title, stats) in enumerate(rows)
        ]

    async def recommendation_quality(self, days: int = 7) -> QualityMetrics:
        """CTR@4, дочитываемость перехода, покрытие каталога и доля повторов."""
        since = datetime.now(UTC) - timedelta(days=days)
        impressions = (
            await self._session.scalar(
                select(func.count())
                .select_from(BehaviorEvent)
                .where(
                    BehaviorEvent.event_type == EventType.POST_IMPRESSION,
                    BehaviorEvent.occurred_at >= since,
                    BehaviorEvent.position < CTR_POSITIONS,
                ),
            )
        ) or 0
        clicks = (
            await self._session.scalar(
                select(func.count())
                .select_from(BehaviorEvent)
                .where(
                    BehaviorEvent.event_type == EventType.REC_CLICK,
                    BehaviorEvent.occurred_at >= since,
                    BehaviorEvent.position < CTR_POSITIONS,
                ),
            )
        ) or 0
        completions = (
            await self._session.scalar(
                select(func.count())
                .select_from(BehaviorEvent)
                .where(
                    BehaviorEvent.event_type == EventType.POST_READ_COMPLETE,
                    BehaviorEvent.occurred_at >= since,
                    BehaviorEvent.surface.is_not(None),
                ),
            )
        ) or 0

        shown = (
            await self._session.scalar(
                select(func.count(func.distinct(BehaviorEvent.post_id)))
                .select_from(BehaviorEvent)
                .where(
                    BehaviorEvent.event_type == EventType.POST_IMPRESSION,
                    BehaviorEvent.occurred_at >= since,
                ),
            )
        ) or 0
        catalog = (
            await self._session.scalar(
                select(func.count()).select_from(Post).where(Post.status == PostStatus.PUBLISHED),
            )
        ) or 1
        requests = (
            await self._session.scalar(
                select(func.count())
                .select_from(RecommendationLog)
                .where(RecommendationLog.created_at >= since),
            )
        ) or 0

        return QualityMetrics(
            ctr_at_4=round(clicks / impressions, 4) if impressions else 0.0,
            transition_completion_rate=round(completions / clicks, 4) if clicks else 0.0,
            catalog_coverage=round(min(1.0, shown / catalog), 4),
            repeat_rate=round(1.0 - min(1.0, shown / max(1, requests)), 4) if requests else 0.0,
            window_days=days,
        )

    async def post_counters(self) -> PostCounters:
        """Счётчики вкладок списка материалов."""
        rows = (
            (
                await self._session.execute(
                    select(Post.status, func.count()).group_by(Post.status),
                )
            )
            .tuples()
            .all()
        )
        counts: dict[PostStatus, int] = dict(rows)
        return PostCounters(
            all=sum(counts.values()),
            published=counts.get(PostStatus.PUBLISHED, 0),
            draft=counts.get(PostStatus.DRAFT, 0),
            scheduled=counts.get(PostStatus.SCHEDULED, 0),
        )

    async def list_posts(self, status: PostStatus | None, limit: int, offset: int) -> list[PostRow]:
        """Список материалов для таблицы админки."""
        stmt = (
            select(Post, PostTranslation.title, PostStats.views)
            .join(
                PostTranslation,
                (PostTranslation.post_id == Post.id) & (PostTranslation.locale == Locale.RU),
            )
            .outerjoin(PostStats, PostStats.post_id == Post.id)
            .order_by(Post.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        if status is not None:
            stmt = stmt.where(Post.status == status)

        rows = (await self._session.execute(stmt)).all()
        return [
            PostRow(
                id=post.id,
                title=title,
                slug=post.slug,
                category=post.category.name_ru if post.category else None,
                status=post.status.value,
                views=views or 0,
                published_at=post.published_at.date() if post.published_at else None,
            )
            for post, title, views in rows
        ]
