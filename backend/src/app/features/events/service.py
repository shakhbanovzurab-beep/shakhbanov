"""Приём поведенческих событий и их свёртка в признаки RecSys."""

import secrets
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events_bus import EventBus, subject_for
from app.core.logging import get_logger
from app.features.events.models import BehaviorEvent, UserPostInteraction
from app.features.events.public_stats import PublicStats
from app.features.events.schemas import EventIn
from app.features.events.signals import SIGNAL_HANDLERS, SIGNAL_WEIGHTS
from app.shared.context import RequestContext

log = get_logger(__name__)


class EventService(PublicStats):
    """Пишет события в БД, публикует их в шину и обновляет свёртки."""

    _HANDLERS = SIGNAL_HANDLERS

    def __init__(self, session: AsyncSession, bus: EventBus) -> None:
        self._session = session
        self._bus = bus

    @staticmethod
    def new_anonymous_id() -> str:
        """Выдаёт идентификатор гостя, если клиент ещё его не получил."""
        return secrets.token_urlsafe(18)

    def _to_row(
        self,
        event: EventIn,
        ctx: RequestContext,
        user_id: UUID | None,
        anonymous_id: str,
    ) -> BehaviorEvent:
        """Складывает клиентское событие с серверным контекстом."""
        return BehaviorEvent(
            occurred_at=event.occurred_at or datetime.now(UTC),
            event_type=event.event_type,
            user_id=user_id,
            anonymous_id=None if user_id else anonymous_id,
            session_id=ctx.session_id,
            post_id=event.post_id,
            surface=event.surface,
            rec_request_id=event.rec_request_id,
            position=event.position,
            value=event.value,
            scroll_depth=event.scroll_depth,
            dwell_seconds=event.dwell_seconds,
            locale=ctx.locale,
            country=ctx.country,
            region=ctx.region,
            device_type=ctx.device_type,
            os_family=ctx.os_family,
            browser_family=ctx.browser_family,
            referrer_host=ctx.referrer_host,
            utm_source=ctx.utm_source,
            payload=dict(event.payload) if event.payload else None,
        )

    async def ingest(
        self,
        events: list[EventIn],
        ctx: RequestContext,
        user_id: UUID | None,
    ) -> tuple[int, str]:
        """Принимает пачку событий; возвращает число принятых и id гостя."""
        anonymous_id = ctx.anonymous_id or self.new_anonymous_id()

        # Публичные счётчики обновляем до вставки событий: признак «первый
        # просмотр» ищется по уже накопленной истории, и свежие строки этой
        # же пачки не должны сами себя обнулять.
        await self._aggregate_public_stats(events, ctx, user_id, anonymous_id)

        rows = [self._to_row(event, ctx, user_id, anonymous_id) for event in events]
        self._session.add_all(rows)

        if user_id is not None:
            for event in events:
                if event.post_id is not None:
                    await self._merge_interaction(user_id, event)

        await self._session.commit()

        for row in rows:
            await self._bus.publish(
                subject_for(row.event_type.value),
                row.event_type.value.encode(),
                headers={"post": str(row.post_id or ""), "user": str(row.user_id or "")},
            )
        return len(rows), anonymous_id

    async def _merge_interaction(self, user_id: UUID, event: EventIn) -> None:
        """Инкрементально обновляет свёртку «пользователь × материал»."""
        if event.post_id is None:
            return
        now = datetime.now(UTC)
        await self._session.execute(
            insert(UserPostInteraction)
            .values(
                user_id=user_id,
                post_id=event.post_id,
                first_interaction_at=now,
                last_interaction_at=now,
            )
            .on_conflict_do_nothing(index_elements=["user_id", "post_id"]),
        )
        row = await self._session.get(UserPostInteraction, (user_id, event.post_id))
        if row is None:  # pragma: no cover — вставка выше это гарантирует
            return

        self._apply_signal(row, event)
        row.last_interaction_at = now
        row.engagement_score = self.engagement_score(row)

    def _apply_signal(self, row: UserPostInteraction, event: EventIn) -> None:
        """Переносит одно событие в счётчики свёртки."""
        handler = self._HANDLERS.get(event.event_type)
        if handler is not None:
            handler(row, event)

    @staticmethod
    def engagement_score(row: UserPostInteraction) -> float:
        """Целевая переменная обучения в диапазоне [0, 1].

        Смешивает неявные сигналы (глубина, дочитывание) с явными
        (избранное, заметки, комментарии, реакции, репост).
        """
        weights = SIGNAL_WEIGHTS
        score = 0.0
        if row.views > 0:
            score += weights["view"]
        score += weights["scroll"] * min(1.0, row.max_scroll_depth)
        if row.completed:
            score += weights["completion"]
        if row.is_favorite:
            score += weights["favorite"]
        if row.notes_count > 0:
            score += weights["note"] * min(1.0, row.notes_count / 3)
        if row.comments_count > 0:
            score += weights["comment"] * min(1.0, row.comments_count / 2)
        if row.reaction_emoji:
            score += weights["reaction"]
        if row.shared:
            score += weights["share"]
        return round(min(1.0, score), 4)

    async def interaction(self, user_id: UUID, post_id: UUID) -> UserPostInteraction | None:
        """Свёртка по конкретной паре — используется сервингом и тестами."""
        return await self._session.get(UserPostInteraction, (user_id, post_id))

    async def recent_post_ids(self, user_id: UUID, limit: int = 50) -> list[UUID]:
        """Последние материалы пользователя — вход последовательной части башни."""
        stmt = (
            select(UserPostInteraction.post_id)
            .where(UserPostInteraction.user_id == user_id)
            .order_by(UserPostInteraction.last_interaction_at.desc())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).all())
