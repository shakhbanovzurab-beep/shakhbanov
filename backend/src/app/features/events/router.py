"""Приём поведенческой телеметрии."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.config import settings
from app.core.deps import OptionalUserDep, SessionDep
from app.core.events_bus import EventBus, get_event_bus
from app.core.ratelimit import EventsRateLimit
from app.features.events.schemas import EventAccepted, EventBatch, EventIn
from app.features.events.service import EventService
from app.shared import anonymous
from app.shared.context import ContextDep

router = APIRouter(prefix="/events", tags=["events"])


def get_service(
    session: SessionDep,
    bus: Annotated[EventBus, Depends(get_event_bus)],
) -> EventService:
    """Зависимость: сервис событий на сессии запроса."""
    return EventService(session, bus)


ServiceDep = Annotated[EventService, Depends(get_service)]


def _remember_anonymous(response: Response, anonymous_id: str, ctx: ContextDep) -> None:
    """Закрепляет идентификатор гостя, чтобы склеить его поведение до регистрации."""
    if ctx.anonymous_id == anonymous_id:
        return
    anonymous.remember(response, anonymous_id, secure=settings.is_production)


@router.post(
    "/",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Отправить событие",
    dependencies=[EventsRateLimit],
)
async def track(
    event: EventIn,
    response: Response,
    service: ServiceDep,
    ctx: ContextDep,
    user: OptionalUserDep,
) -> EventAccepted:
    """Принимает одно событие; работает и для гостей."""
    accepted, anonymous_id = await service.ingest([event], ctx, user.id if user else None)
    _remember_anonymous(response, anonymous_id, ctx)
    return EventAccepted(accepted=accepted, anonymous_id=anonymous_id)


@router.post(
    "/batch",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Отправить пачку событий",
    dependencies=[EventsRateLimit],
)
async def track_batch(
    batch: EventBatch,
    response: Response,
    service: ServiceDep,
    ctx: ContextDep,
    user: OptionalUserDep,
) -> EventAccepted:
    """Принимает накопленную клиентом пачку — один запрос вместо десятка."""
    accepted, anonymous_id = await service.ingest(batch.events, ctx, user.id if user else None)
    _remember_anonymous(response, anonymous_id, ctx)
    return EventAccepted(accepted=accepted, anonymous_id=anonymous_id)
