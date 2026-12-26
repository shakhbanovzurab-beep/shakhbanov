"""Эндпоинты рекомендательной выдачи."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query

from app.core.deps import OptionalUserDep, SessionDep
from app.core.errors import NotFoundError
from app.features.posts.repository import PostRepository
from app.features.recsys.schemas import RecommendationItem, RecommendationResponse
from app.features.recsys.service import RecommendationService
from app.shared.context import ContextDep
from app.shared.enums import RecSurface

router = APIRouter(prefix="/recommendations", tags=["recsys"])

SlugPath = Annotated[str, Path(pattern=r"^[a-z0-9-]{1,200}$", description="Слаг материала")]


def get_service(session: SessionDep) -> RecommendationService:
    """Зависимость: рекомендательный сервис на сессии запроса."""
    return RecommendationService(session)


ServiceDep = Annotated[RecommendationService, Depends(get_service)]


@router.get("/", summary="Персональная выдача")
async def recommend(
    *,
    service: ServiceDep,
    ctx: ContextDep,
    user: OptionalUserDep,
    surface: Annotated[RecSurface, Query(description="Поверхность показа")],
    limit: Annotated[int | None, Query(ge=1, le=24)] = None,
    exclude: Annotated[list[UUID] | None, Query(description="Что не показывать")] = None,
) -> RecommendationResponse:
    """Возвращает выдачу для поверхности.

    `request_id` из ответа клиент обязан вернуть в событиях показа и клика —
    иначе CTR по поверхности посчитать нельзя.
    """
    return await service.recommend(
        surface,
        ctx.locale,
        user_id=user.id if user else None,
        anonymous_id=ctx.anonymous_id,
        exclude=exclude,
        limit=limit,
    )


@router.get("/similar/{slug}", summary="Похожие материалы")
async def similar(
    *,
    slug: SlugPath,
    service: ServiceDep,
    session: SessionDep,
    ctx: ContextDep,
    limit: Annotated[int, Query(ge=1, le=12)] = 3,
) -> list[RecommendationItem]:
    """Материалы, близкие к текущему по вектору содержания."""
    post = await PostRepository(session).get_by_slug(slug, locale=ctx.locale)
    if post is None or post.translation(ctx.locale) is None:
        raise NotFoundError(f"Материал «{slug}» не найден")
    return await service.similar_to(post, ctx.locale, limit)
