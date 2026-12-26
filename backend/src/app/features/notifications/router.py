"""Эндпоинты уведомлений."""

from collections.abc import AsyncIterable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, status
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.core.deps import CurrentUserDep, SessionDep
from app.core.pagination import CursorPage, CursorQuery
from app.core.ratelimit import ReadRateLimit
from app.features.notifications.realtime import watch_unread
from app.features.notifications.schemas import NotificationRead, UnreadCount
from app.features.notifications.service import NotificationService
from app.features.notifications.service.feed import DEFAULT_PAGE, MAX_PAGE
from app.shared.context import ContextDep

router = APIRouter(
    prefix="/notifications",
    tags=["notifications"],
    dependencies=[ReadRateLimit],
)

# Сколько идентификаторов принимается за раз. Отметка «прочитано» приходит
# группой: свёрнутая в ленте строка несёт под собой десяток событий.
MAX_IDS = 200

IdList = Annotated[list[UUID], Body(max_length=MAX_IDS, embed=True)]

# Через сколько браузер переоткрывает оборванный поток. Пятнадцать секунд, а не
# три секунды по умолчанию: обрыв здесь означает либо истёкший access-токен,
# либо перезапуск API, и в обоих случаях частые попытки только мешают.
RECONNECT_HINT_MS = 15_000


def get_service(session: SessionDep) -> NotificationService:
    """Зависимость: сервис уведомлений на сессии запроса."""
    return NotificationService(session)


ServiceDep = Annotated[NotificationService, Depends(get_service)]


@router.get("/", summary="Мои уведомления")
async def list_notifications(
    *,
    service: ServiceDep,
    ctx: ContextDep,
    user: CurrentUserDep,
    cursor: CursorQuery = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = DEFAULT_PAGE,
    unread: Annotated[bool, Query(description="Только непрочитанные")] = False,
) -> CursorPage[NotificationRead]:
    """Лента уведомлений, свежие сверху."""
    return await service.feed(
        user.id,
        ctx.locale,
        limit=limit,
        cursor=cursor,
        unread_only=unread,
    )


@router.get("/unread", summary="Счётчик непрочитанных")
async def unread(service: ServiceDep, user: CurrentUserDep) -> UnreadCount:
    """Число непрочитанных уведомлений для бейджа."""
    return UnreadCount(unread=await service.unread_count(user.id))


@router.get(
    "/stream",
    response_class=EventSourceResponse,
    summary="Живой счётчик непрочитанных",
)
async def stream_unread(
    service: ServiceDep,
    user: CurrentUserDep,
) -> AsyncIterable[ServerSentEvent]:
    """Отдаёт число непрочитанных по мере его изменения.

    Первым событием уходит текущее число: вкладка, только что открывшая
    поток, не должна ждать первого изменения, чтобы узнать, есть ли у неё
    непрочитанное.

    Дальше — только изменения и комментарий-пульс между ними. Пульс не
    украшение: соединение, по которому долго ничего не идёт, закрывают и
    прокси, и мобильные операторы, а закрытое соединение браузер откроет
    заново — то есть тихий поток стоил бы больше, чем шумный.

    Группы ограничения частоты здесь нет намеренно. Соединение одно на
    вкладку и живёт часами; счётчик, который его открывает, уже ограничен
    на своей ручке, а лимит на само подключение отсчитывал бы окно в минуту
    для события, случающегося раз в час.
    """
    yield ServerSentEvent(
        data=UnreadCount(unread=await service.unread_count(user.id)).model_dump(),
        event="unread",
        retry=RECONNECT_HINT_MS,
    )
    async for unread in watch_unread(user.id):
        if unread is None:
            yield ServerSentEvent(comment="ping")
            continue
        yield ServerSentEvent(data=UnreadCount(unread=unread).model_dump(), event="unread")


@router.post("/read", summary="Отметить прочитанными")
async def mark_read(ids: IdList, service: ServiceDep, user: CurrentUserDep) -> UnreadCount:
    """Гасит указанные уведомления и возвращает новый счётчик."""
    return await service.mark_read(user.id, ids)


@router.post("/read-all", summary="Отметить всё прочитанным")
async def mark_all_read(service: ServiceDep, user: CurrentUserDep) -> UnreadCount:
    """Гасит бейдж целиком."""
    return await service.mark_all_read(user.id)


@router.post("/remove", summary="Удалить уведомления")
async def remove(ids: IdList, service: ServiceDep, user: CurrentUserDep) -> UnreadCount:
    """Удаляет указанные уведомления. Идемпотентно."""
    return await service.remove(user.id, ids)


@router.delete(
    "/read",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Очистить прочитанное",
)
async def clear_read(service: ServiceDep, user: CurrentUserDep) -> None:
    """Убирает всё прочитанное разом. Непрочитанное остаётся на месте."""
    await service.clear_read(user.id)
