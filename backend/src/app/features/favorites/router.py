"""Эндпоинты избранного."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.deps import CurrentUserDep, SessionDep
from app.core.pagination import CursorPage, CursorQuery
from app.core.ratelimit import ReadRateLimit, WriteRateLimit
from app.features.favorites.schemas import (
    FavoriteIds,
    FavoriteItem,
    FavoriteState,
    FavoriteToggled,
)
from app.features.favorites.service import (
    DEFAULT_PAGE,
    MAX_PAGE,
    MAX_STATE_IDS,
    FavoriteService,
)
from app.shared.context import ContextDep

router = APIRouter(prefix="/favorites", tags=["favorites"], dependencies=[ReadRateLimit])


def get_service(session: SessionDep) -> FavoriteService:
    """Зависимость: сервис избранного на сессии запроса."""
    return FavoriteService(session)


ServiceDep = Annotated[FavoriteService, Depends(get_service)]


@router.get("/", summary="Моё избранное")
async def list_favorites(
    service: ServiceDep,
    ctx: ContextDep,
    user: CurrentUserDep,
    cursor: CursorQuery = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = DEFAULT_PAGE,
) -> CursorPage[FavoriteItem]:
    """Сохранённые материалы, свежие сверху."""
    return await service.list_items(user.id, ctx.locale, limit=limit, cursor=cursor)


@router.get("/count", summary="Сколько у меня сохранено")
async def count_favorites(service: ServiceDep, user: CurrentUserDep) -> dict[str, int]:
    """Общее число сохранённых материалов."""
    return {"total": await service.count(user.id)}


@router.get("/state", summary="Состояние кнопок «сохранить»")
async def favorites_state(
    service: ServiceDep,
    user: CurrentUserDep,
    post_ids: Annotated[
        list[UUID],
        Query(max_length=MAX_STATE_IDS, description="Материалы, о которых спрашивают"),
    ],
) -> FavoriteState:
    """Какие из перечисленных материалов сохранены этим читателем.

    Одна ручка на страницу, а не по запросу на карточку: лента показывает
    десятки материалов сразу, и признак у каждого стоил бы десятки запросов.
    """
    return FavoriteState(saved=await service.saved_among(user.id, post_ids))


@router.put("/{post_id}", summary="Сохранить материал", dependencies=[WriteRateLimit])
async def add_favorite(
    post_id: UUID,
    service: ServiceDep,
    user: CurrentUserDep,
) -> FavoriteToggled:
    """Идемпотентно добавляет материал в избранное."""
    await service.add(user.id, post_id)
    return FavoriteToggled(
        post_id=post_id,
        is_favorite=True,
        total=await service.count(user.id),
    )


@router.delete("/{post_id}", summary="Убрать из избранного", dependencies=[WriteRateLimit])
async def remove_favorite(
    post_id: UUID,
    service: ServiceDep,
    user: CurrentUserDep,
) -> FavoriteToggled:
    """Идемпотентно убирает материал из избранного."""
    await service.remove(user.id, post_id)
    return FavoriteToggled(
        post_id=post_id,
        is_favorite=False,
        total=await service.count(user.id),
    )


@router.post("/remove", summary="Убрать несколько", dependencies=[WriteRateLimit])
async def remove_favorites(
    payload: FavoriteIds,
    service: ServiceDep,
    user: CurrentUserDep,
) -> dict[str, int]:
    """Убирает несколько материалов из избранного разом."""
    removed = await service.remove_many(user.id, payload.ids)
    return {"removed": removed, "total": await service.count(user.id)}
