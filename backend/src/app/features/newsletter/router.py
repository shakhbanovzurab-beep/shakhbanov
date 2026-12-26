"""Эндпоинты подписки на письмо."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, EmailStr, Field

from app.core.deps import SessionDep
from app.core.ratelimit import WriteRateLimit
from app.features.newsletter.service import NewsletterService
from app.shared import turnstile
from app.shared.context import ContextDep

router = APIRouter(prefix="/newsletter", tags=["newsletter"])


class SubscribeRequest(BaseModel):
    """Заявка на подписку."""

    email: EmailStr
    source: Annotated[str | None, Field(max_length=64)] = None
    captcha_token: Annotated[str | None, Field(max_length=4096)] = None


def get_service(session: SessionDep) -> NewsletterService:
    """Зависимость: сервис подписки на сессии запроса."""
    return NewsletterService(session)


ServiceDep = Annotated[NewsletterService, Depends(get_service)]


@router.post(
    "/subscribe",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Подписаться",
    dependencies=[WriteRateLimit],
)
async def subscribe(
    payload: SubscribeRequest,
    service: ServiceDep,
    ctx: ContextDep,
) -> dict[str, str]:
    """Ответ одинаков и для нового адреса, и для уже подписанного.

    Проверка «я не робот» обязательна: без неё эндпоинт принимал произвольные
    чужие адреса без счёта и складывал их в базу, а теперь ещё и отправлял бы
    по ним письма.
    """
    await turnstile.verify(
        payload.captcha_token,
        action=turnstile.ACTION_NEWSLETTER,
        remote_ip=ctx.ip_address,
    )
    await service.subscribe(payload.email, ctx.locale, payload.source)
    return {"status": "sent"}


@router.post(
    "/confirm/{token}",
    summary="Подтвердить адрес",
    dependencies=[WriteRateLimit],
)
async def confirm(token: str, service: ServiceDep) -> dict[str, str]:
    """Подтверждение по ссылке из письма."""
    await service.confirm(token)
    return {"status": "confirmed"}


@router.post(
    "/unsubscribe/{token}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Отписаться",
    dependencies=[WriteRateLimit],
)
async def unsubscribe(token: str, service: ServiceDep) -> None:
    """Отписка в один клик."""
    await service.unsubscribe(token)
