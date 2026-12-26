"""Эндпоинты справочников."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.core.deps import SessionDep
from app.features.taxonomy.schemas import CategoryRead, SeriesRead, TagRead
from app.features.taxonomy.service import TaxonomyService
from app.shared.context import ContextDep

router = APIRouter(prefix="/taxonomy", tags=["taxonomy"])


def get_service(session: SessionDep) -> TaxonomyService:
    """Зависимость: сервис справочников на сессии запроса."""
    return TaxonomyService(session)


ServiceDep = Annotated[TaxonomyService, Depends(get_service)]
SlugPath = Annotated[str, Path(pattern=r"^[a-z0-9-]{1,140}$", description="Слаг тега")]


@router.get("/categories", summary="Разделы блога")
async def list_categories(service: ServiceDep, ctx: ContextDep) -> list[CategoryRead]:
    """Разделы с числом опубликованных материалов."""
    return await service.categories(ctx.locale)


@router.get("/tags", summary="Теги")
async def list_tags(
    service: ServiceDep,
    ctx: ContextDep,
    limit: Annotated[int, Query(ge=1, le=300)] = 100,
) -> list[TagRead]:
    """Теги, отсортированные по числу материалов."""
    return await service.tags(ctx.locale, limit)


@router.get("/tags/{slug}", summary="Тег")
async def get_tag(slug: SlugPath, service: ServiceDep, ctx: ContextDep) -> TagRead:
    """Тег со счётчиком материалов — заголовок его страницы."""
    return await service.tag_by_slug(slug, ctx.locale)


@router.get("/series", summary="Серии материалов")
async def list_series(service: ServiceDep, ctx: ContextDep) -> list[SeriesRead]:
    """Серии в порядке, заданном редакцией."""
    return await service.series(ctx.locale)
