"""Эндпоинт формы «Есть вопрос»."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.deps import SessionDep
from app.core.ratelimit import WriteRateLimit
from app.features.feedback.schemas import FeedbackAccepted, FeedbackCreate
from app.features.feedback.service import FeedbackService
from app.shared import turnstile
from app.shared.context import ContextDep

router = APIRouter(prefix="/feedback", tags=["feedback"])


def get_service(session: SessionDep) -> FeedbackService:
    """Зависимость: сервис обращений на сессии запроса."""
    return FeedbackService(session)


ServiceDep = Annotated[FeedbackService, Depends(get_service)]


@router.post(
    "/questions",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Задать вопрос",
    dependencies=[WriteRateLimit],
)
async def ask(
    payload: FeedbackCreate,
    service: ServiceDep,
    ctx: ContextDep,
) -> FeedbackAccepted:
    """Принимает вопрос читателя.

    Проверка «я не робот» стоит перед всем остальным и под собственным
    действием: токен, полученный на форме подписки или на форме входа, к этой
    форме не подходит. Без неё открытый эндпоинт, который шлёт письмо на любой
    указанный адрес, был бы готовой рассыльной машиной за наш счёт.
    """
    await turnstile.verify(
        payload.captcha_token,
        action=turnstile.ACTION_FEEDBACK,
        remote_ip=ctx.ip_address,
    )
    await service.submit(
        name=payload.name,
        email=payload.email,
        body=payload.body,
        ctx=ctx,
    )
    return FeedbackAccepted()
