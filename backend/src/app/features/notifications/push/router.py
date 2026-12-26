"""Эндпоинты push: состояние, подписка устройства, отписка и проверка."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, status

from app.core.deps import CurrentUserDep, SessionDep
from app.core.errors import ConflictError
from app.core.ratelimit import ReadRateLimit, WriteRateLimit
from app.features.notifications.push.schemas import EndpointIn, PushState, RenewIn, SubscriptionIn
from app.features.notifications.push.service import PushService

router = APIRouter(prefix="/notifications/push", tags=["notifications"])

UserAgent = Annotated[str | None, Header(alias="User-Agent")]


def get_service(session: SessionDep) -> PushService:
    """Зависимость: сервис подписок на сессии запроса."""
    return PushService(session)


ServiceDep = Annotated[PushService, Depends(get_service)]


def _required(body: EndpointIn) -> str:
    """Адрес подписки, без которого действие не имеет смысла."""
    if not body.endpoint:
        raise ConflictError("Не указан адрес подписки", code="push_endpoint_missing")
    return body.endpoint


@router.post("/state", summary="Состояние push", dependencies=[ReadRateLimit])
async def push_state(body: EndpointIn, service: ServiceDep, user: CurrentUserDep) -> PushState:
    """Настроен ли push, какие устройства подписаны и известно ли это."""
    return await service.state(user, body.endpoint)


@router.post("/subscriptions", summary="Подписать браузер", dependencies=[WriteRateLimit])
async def subscribe(
    body: SubscriptionIn,
    service: ServiceDep,
    user: CurrentUserDep,
    agent: UserAgent = None,
) -> PushState:
    """Сохраняет подписку браузера. Повторная подписка того же браузера её обновляет."""
    return await service.subscribe(user, body, agent)


@router.post("/unsubscribe", summary="Отписать этот браузер", dependencies=[WriteRateLimit])
async def unsubscribe(body: EndpointIn, service: ServiceDep, user: CurrentUserDep) -> PushState:
    """Удаляет подписку браузера, который просит. Идемпотентно."""
    return await service.unsubscribe(user, _required(body))


@router.delete(
    "/subscriptions/{device_id}",
    summary="Отписать устройство",
    dependencies=[WriteRateLimit],
)
async def remove_device(device_id: UUID, service: ServiceDep, user: CurrentUserDep) -> PushState:
    """Удаляет одно устройство из списка. Чужое устройство не затрагивается."""
    return await service.remove_device(user, device_id)


@router.delete("/subscriptions", summary="Отписать все устройства", dependencies=[WriteRateLimit])
async def remove_all(service: ServiceDep, user: CurrentUserDep) -> PushState:
    """Выключает push на всех устройствах читателя разом."""
    return await service.remove_device(user, None)


@router.post(
    "/test",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Проверочный push",
    dependencies=[WriteRateLimit],
)
async def send_test(body: EndpointIn, service: ServiceDep, user: CurrentUserDep) -> None:
    """Отправляет проверочное сообщение на этот браузер сразу."""
    await service.send_test(user, _required(body))


@router.post(
    "/renew",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Сменить подписку браузера",
    dependencies=[WriteRateLimit],
)
async def renew(body: RenewIn, service: ServiceDep) -> None:
    """Переносит подписку на новый адрес по просьбе сервис-воркера.

    Без сессии намеренно: браузер меняет подписку когда захочет — ночью,
    без открытой вкладки, после истечения входа. Право подтверждает знание
    прежнего адреса подписки (см. `PushService.renew`).
    """
    await service.renew(body.old_endpoint, body.subscription)
