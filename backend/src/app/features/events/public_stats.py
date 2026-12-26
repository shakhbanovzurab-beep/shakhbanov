"""Публичные счётчики материала: просмотры, сеансы чтения и дочитывания."""

from uuid import UUID

from sqlalchemy import Float, cast, func, select
from sqlalchemy.dialects.postgresql import Insert, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.events.models import BehaviorEvent
from app.features.events.schemas import EventIn
from app.features.posts.models import PostStats
from app.shared.context import RequestContext
from app.shared.enums import DeviceType, EventType


class PublicStats:
    """Обновляет публичные счётчики материала по событию."""

    _session: AsyncSession

    async def _aggregate_public_stats(
        self,
        events: list[EventIn],
        ctx: RequestContext,
        user_id: UUID | None,
        anonymous_id: str,
    ) -> None:
        """Переносит просмотры и продолжительность чтения в `post_stats`.

        Счётчики видит каждый читатель, поэтому они обновляются и для гостей.
        Трафик роботов в них не попадает: краулер не читатель, а его визиты
        исказили бы и просмотры, и среднее время на странице.
        """
        if ctx.device_type is DeviceType.BOT:
            return

        counted_views: set[UUID] = set()
        for event in events:
            post_id = event.post_id
            if post_id is None:
                continue
            if event.event_type is EventType.POST_VIEW:
                # Пачка может содержать два просмотра одного материала —
                # уникальным считаем только первый из них.
                is_unique = post_id not in counted_views and await self._is_first_view(
                    post_id,
                    user_id,
                    anonymous_id,
                )
                counted_views.add(post_id)
                await self._count_view(post_id, is_unique=is_unique)
            elif event.event_type is EventType.POST_SCROLL:
                await self._count_reading_session(post_id, event)
            elif event.event_type is EventType.POST_READ_COMPLETE:
                await self._count_completion(post_id)

    async def _is_first_view(
        self,
        post_id: UUID,
        user_id: UUID | None,
        anonymous_id: str,
    ) -> bool:
        """Открывает ли этот читатель материал впервые."""
        owner = (
            BehaviorEvent.user_id == user_id
            if user_id is not None
            else BehaviorEvent.anonymous_id == anonymous_id
        )
        stmt = (
            select(BehaviorEvent.id)
            .where(
                BehaviorEvent.post_id == post_id,
                BehaviorEvent.event_type == EventType.POST_VIEW,
                owner,
            )
            .limit(1)
        )
        return await self._session.scalar(stmt) is None

    @staticmethod
    def _stats_upsert(post_id: UUID, initial: dict[str, object]) -> Insert:
        """Заготовка upsert-а: у материала может ещё не быть строки счётчиков."""
        return insert(PostStats).values(post_id=post_id, **initial)

    async def _count_view(self, post_id: UUID, *, is_unique: bool) -> None:
        """Просмотр материала и, при первом визите, уникальный читатель."""
        unique = int(is_unique)
        stmt = self._stats_upsert(post_id, {"views": 1, "unique_readers": unique})
        await self._session.execute(
            stmt.on_conflict_do_update(
                index_elements=["post_id"],
                set_={
                    "views": PostStats.views + 1,
                    "unique_readers": PostStats.unique_readers + unique,
                    "updated_at": func.now(),
                },
            ),
        )

    async def _count_reading_session(self, post_id: UUID, event: EventIn) -> None:
        """Продолжительность чтения и средняя глубина прокрутки.

        Сессией чтения считается только отчёт с временем: клиент шлёт его
        при уходе со страницы вместе с глубиной, поэтому `read_sessions`
        служит общим знаменателем и для среднего времени, и для дочитываний.
        """
        dwell = event.dwell_seconds
        if dwell is None:
            return

        sessions = PostStats.read_sessions + 1
        updates: dict[str, object] = {
            "read_sessions": sessions,
            "total_dwell_seconds": PostStats.total_dwell_seconds + dwell,
            # Знаменатель вырос — доля дочитываний пересчитывается вместе с ним.
            "completion_rate": func.least(
                1.0,
                cast(PostStats.completions, Float) / sessions,
            ),
            "updated_at": func.now(),
        }
        initial: dict[str, object] = {"read_sessions": 1, "total_dwell_seconds": dwell}

        depth = event.scroll_depth
        if depth is not None:
            # Точное скользящее среднее: прошлое среднее восстанавливает сумму.
            updates["avg_scroll_depth"] = (
                PostStats.avg_scroll_depth * PostStats.read_sessions + depth
            ) / sessions
            initial["avg_scroll_depth"] = depth

        stmt = self._stats_upsert(post_id, initial)
        await self._session.execute(
            stmt.on_conflict_do_update(index_elements=["post_id"], set_=updates),
        )

    async def _count_completion(self, post_id: UUID) -> None:
        """Дочитывание материала до конца."""
        completions = PostStats.completions + 1
        stmt = self._stats_upsert(post_id, {"completions": 1, "completion_rate": 1.0})
        await self._session.execute(
            stmt.on_conflict_do_update(
                index_elements=["post_id"],
                set_={
                    "completions": completions,
                    "completion_rate": func.least(
                        1.0,
                        cast(completions, Float) / func.greatest(PostStats.read_sessions, 1),
                    ),
                    "updated_at": func.now(),
                },
            ),
        )
