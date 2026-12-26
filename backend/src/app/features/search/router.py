"""Эндпоинты поиска и командной палитры."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.deps import SessionDep
from app.core.ratelimit import SearchRateLimit
from app.features.search.schemas import PaletteResponse, SearchResponse
from app.features.search.service import SearchService
from app.shared.context import ContextDep

router = APIRouter(prefix="/search", tags=["search"])


def get_service(session: SessionDep) -> SearchService:
    """Зависимость: сервис поиска на сессии запроса."""
    return SearchService(session)


ServiceDep = Annotated[SearchService, Depends(get_service)]
QueryParam = Annotated[str, Query(min_length=1, max_length=200, description="Поисковый запрос")]


@router.get("/", summary="Поиск по блогу", dependencies=[SearchRateLimit])
async def search(
    service: ServiceDep,
    ctx: ContextDep,
    q: QueryParam,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> SearchResponse:
    """Полнотекстовый поиск с ранжированием: заголовок весит больше тела."""
    return await service.search(q, ctx.locale, limit)


@router.get("/palette", summary="Командная палитра", dependencies=[SearchRateLimit])
async def palette(
    service: ServiceDep,
    ctx: ContextDep,
    q: Annotated[str, Query(max_length=200)] = "",
) -> PaletteResponse:
    """Материалы, разделы и действия для палитры по ⌘K."""
    return await service.palette(q, ctx.locale)
