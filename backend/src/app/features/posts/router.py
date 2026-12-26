"""HTTP-эндпоинты материалов."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query

from app.core.deps import CurrentUserDep, SessionDep, StaffUserDep
from app.core.pagination import Page, PageParams
from app.core.ratelimit import SearchRateLimit, WriteRateLimit
from app.features.posts.editing import PostEditor
from app.features.posts.schemas import (
    ContinueReadingItem,
    PostCard,
    PostCreate,
    PostDetail,
    PostListFilters,
    PostStatsRead,
    PostUpdate,
    ReadingProgressWrite,
    SlugResolution,
    SortOrder,
)
from app.features.posts.service import PostService
from app.shared.context import ContextDep

router = APIRouter(prefix="/posts", tags=["posts"])

SlugPath = Annotated[str, Path(pattern=r"^[a-z0-9-]{1,200}$", description="Слаг материала")]


def get_service(session: SessionDep) -> PostService:
    """Зависимость: сервис материалов на сессии запроса."""
    return PostService(session)


def get_editor(session: SessionDep) -> PostEditor:
    """Зависимость: редакционная запись на сессии запроса."""
    return PostEditor(session)


ServiceDep = Annotated[PostService, Depends(get_service)]
EditorDep = Annotated[PostEditor, Depends(get_editor)]


def post_list_filters(
    *,
    category: Annotated[str | None, Query(max_length=140, description="Слаг раздела")] = None,
    exclude_category: Annotated[
        str | None, Query(max_length=140, description="Слаг раздела, который исключить")
    ] = None,
    tag: Annotated[str | None, Query(max_length=140, description="Слаг тега")] = None,
    series: Annotated[str | None, Query(max_length=140, description="Слаг серии")] = None,
    author: Annotated[str | None, Query(max_length=140, description="Слаг автора")] = None,
    q: Annotated[str | None, Query(max_length=200, description="Поисковый запрос")] = None,
    sort: Annotated[SortOrder, Query(description="Порядок выдачи")] = "new",
) -> PostListFilters:
    """Собирает фильтры списка из query-параметров."""
    return PostListFilters(
        category=category,
        exclude_category=exclude_category,
        tag=tag,
        series=series,
        author=author,
        query=q,
        sort=sort,
    )


FiltersDep = Annotated[PostListFilters, Depends(post_list_filters)]
PageParamsDep = Annotated[PageParams, Depends()]


@router.get("/", summary="Список материалов", dependencies=[SearchRateLimit])
async def list_posts(
    service: ServiceDep,
    ctx: ContextDep,
    filters: FiltersDep,
    page: PageParamsDep,
) -> Page[PostCard]:
    """Отдаёт страницу опубликованных материалов под фильтры и язык читателя."""
    items, total = await service.list_posts(
        filters,
        ctx.locale,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


@router.get("/continue", summary="Продолжить чтение")
async def continue_reading(
    service: ServiceDep,
    ctx: ContextDep,
    user: CurrentUserDep,
    limit: Annotated[int, Query(ge=1, le=10)] = 3,
) -> list[ContinueReadingItem]:
    """Материалы, начатые читателем и не дочитанные до конца."""
    return await service.continue_reading(user.id, ctx.locale, limit)


@router.post("/", status_code=201, summary="Создать материал")
async def create_post(
    payload: PostCreate,
    editor: EditorDep,
    user: StaffUserDep,
) -> PostDetail:
    """Заводит материал и разносит публикацию по индексам и кэшам."""
    return await editor.create(payload, user)


@router.patch("/{post_id}", summary="Правка материала")
async def update_post(
    post_id: UUID,
    payload: PostUpdate,
    editor: EditorDep,
    user: StaffUserDep,
) -> PostDetail:
    """Обновляет материал; прежний адрес остаётся в истории редиректов.

    Пользователь доезжает до редактора, а не остаётся в `_`: право на правку
    зависит от того, чей это материал, и решение принимает слой записи.
    """
    return await editor.update(post_id, payload, user)


@router.get("/{slug}", summary="Материал целиком")
async def get_post(slug: SlugPath, service: ServiceDep, ctx: ContextDep) -> PostDetail:
    """Страница статьи со всеми SEO-полями и оглавлением."""
    return await service.get_detail(slug, ctx.locale)


@router.get("/{slug}/stats", summary="Счётчики материала")
async def get_post_stats(slug: SlugPath, service: ServiceDep) -> PostStatsRead:
    """Свежие просмотры и продолжительность чтения в обход кэша страницы."""
    return await service.stats(slug)


@router.get("/{slug}/series", summary="Соседние материалы серии")
async def get_series_neighbours(
    slug: SlugPath,
    service: ServiceDep,
    ctx: ContextDep,
) -> list[PostCard]:
    """Другие материалы той же серии в порядке чтения."""
    return await service.series_neighbours(slug, ctx.locale)


@router.get("/{slug}/related", summary="Похожие материалы")
async def get_related(
    slug: SlugPath,
    service: ServiceDep,
    ctx: ContextDep,
    limit: Annotated[int, Query(ge=1, le=12)] = 4,
) -> list[PostCard]:
    """Перелинковка по темам: одна и та же для читателя и для краулера."""
    return await service.related(slug, ctx.locale, limit)


@router.get("/{slug}/canonical", summary="Действующий адрес материала")
async def get_canonical_slug(
    slug: SlugPath,
    service: ServiceDep,
    ctx: ContextDep,
) -> SlugResolution:
    """Куда вести 301, если материал переехал с этого адреса.

    Адрес возвращается на языке читателя: прежний слаг общий на материал, а
    живая страница у каждой языковой версии своя.
    """
    return SlugResolution(slug=await service.current_slug(slug, ctx.locale))


@router.post(
    "/{post_id}/progress",
    status_code=204,
    summary="Сохранить прогресс чтения",
    dependencies=[WriteRateLimit],
)
async def save_progress(
    post_id: UUID,
    payload: ReadingProgressWrite,
    service: ServiceDep,
    user: CurrentUserDep,
) -> None:
    """Принимает отчёт клиента о глубине и времени чтения."""
    await service.save_progress(user.id, post_id, payload)
