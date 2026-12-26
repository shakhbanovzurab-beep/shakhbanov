"""Эндпоинты комментариев и премодерации."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.deps import CurrentUserDep, EditorUserDep, OptionalUserDep, SessionDep
from app.core.pagination import CursorPage, CursorQuery
from app.core.ratelimit import ReadRateLimit, WriteRateLimit
from app.features.comments.inbox import (
    DEFAULT_PAGE as MY_COMMENTS_PAGE,
)
from app.features.comments.inbox import (
    MAX_PAGE as MY_COMMENTS_PAGE_MAX,
)
from app.features.comments.inbox import CommentInbox
from app.features.comments.schemas import (
    CommentCreate,
    CommentPage,
    CommentSubmitted,
    CommentUpdate,
    ModerationDecision,
    ModerationItem,
    MyComment,
    VoteRequest,
    VoteResult,
)
from app.features.comments.service import CommentService
from app.features.comments.service.rules import MAX_ROOTS_PER_PAGE
from app.shared.context import ContextDep
from app.shared.enums import ModerationStatus

router = APIRouter(tags=["comments"])


def get_service(session: SessionDep) -> CommentService:
    """Зависимость: сервис комментариев на сессии запроса."""
    return CommentService(session)


ServiceDep = Annotated[CommentService, Depends(get_service)]


def get_inbox(session: SessionDep) -> CommentInbox:
    """Зависимость: раздел «Комментарии» кабинета на сессии запроса."""
    return CommentInbox(session)


InboxDep = Annotated[CommentInbox, Depends(get_inbox)]


@router.get("/posts/{post_id}/comments", summary="Дерево комментариев")
async def list_comments(
    *,
    post_id: UUID,
    service: ServiceDep,
    ctx: ContextDep,
    user: OptionalUserDep,
    limit: Annotated[int, Query(ge=1, le=MAX_ROOTS_PER_PAGE)] = MAX_ROOTS_PER_PAGE,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CommentPage:
    """Страница корневых веток обсуждения вместе с их ответами.

    Ответ ограничен страницей. Раньше отдавалось всё дерево целиком, и объём
    ответа определяла самая обсуждаемая статья на сайте.
    """
    items, total = await service.tree(
        post_id,
        user.id if user else None,
        locale=ctx.locale,
        limit=limit,
        offset=offset,
    )
    count = await service.count_approved(post_id, ctx.locale)
    return CommentPage(items=items, total=total, limit=limit, offset=offset, count=count)


@router.post(
    "/posts/{post_id}/comments",
    status_code=status.HTTP_201_CREATED,
    summary="Оставить комментарий",
    dependencies=[WriteRateLimit],
)
async def create_comment(
    post_id: UUID,
    payload: CommentCreate,
    service: ServiceDep,
    ctx: ContextDep,
    user: CurrentUserDep,
) -> CommentSubmitted:
    """Принимает комментарий; он появится после премодерации.

    Нарушение правил отклоняется прямо здесь ошибкой `content_rejected` с
    причиной: сохранять такой текст незачем, а читателю нужно понимать, что
    исправить.

    Писать может только вошедший аккаунт. Гостевой формы на сайте нет, и
    оставлять гостю дверь в API значило бы пускать ботов мимо сайта: каждая
    их попытка оплачивалась бы запросом к модели модерации. Аккаунт уже прошёл
    капчу на входе, и злоупотребление стоит ему аккаунта.
    """
    comment = await service.create(post_id, payload, user, locale=ctx.locale)
    return CommentSubmitted(id=comment.id, status=comment.status)


@router.patch(
    "/comments/{comment_id}",
    summary="Изменить комментарий",
    dependencies=[WriteRateLimit],
)
async def update_comment(
    comment_id: UUID,
    payload: CommentUpdate,
    service: ServiceDep,
    user: CurrentUserDep,
) -> CommentSubmitted:
    """Новая редакция своего комментария; правка проходит ту же модерацию."""
    comment = await service.update(comment_id, payload, user)
    return CommentSubmitted(id=comment.id, status=comment.status)


@router.delete(
    "/comments/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить комментарий",
)
async def delete_comment(
    comment_id: UUID,
    service: ServiceDep,
    user: CurrentUserDep,
) -> Response:
    """Убирает свой комментарий; под веткой с ответами остаётся заглушка."""
    await service.remove(comment_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/comments/{comment_id}/vote",
    summary="Голос за комментарий",
    dependencies=[WriteRateLimit],
)
async def vote(
    comment_id: UUID,
    payload: VoteRequest,
    service: ServiceDep,
    user: CurrentUserDep,
) -> VoteResult:
    """Ставит, меняет или снимает голос."""
    return await service.vote(comment_id, user.id, payload.value)


@router.get("/me/comments", summary="Мои комментарии", dependencies=[ReadRateLimit])
async def my_comments(
    *,
    inbox: InboxDep,
    ctx: ContextDep,
    user: CurrentUserDep,
    cursor: CursorQuery = None,
    limit: Annotated[int, Query(ge=1, le=MY_COMMENTS_PAGE_MAX)] = MY_COMMENTS_PAGE,
    status_filter: Annotated[
        ModerationStatus | None,
        Query(alias="status", description="Только комментарии в этом состоянии"),
    ] = None,
) -> CursorPage[MyComment]:
    """Свои комментарии вместе с материалом, к которому они оставлены.

    Курсор, а не смещение: список растёт сверху с каждой новой репликой, и на
    второй странице со смещением читатель увидел бы часть первой заново.
    """
    return await inbox.list_for_author(
        user.id,
        ctx.locale,
        limit=limit,
        cursor=cursor,
        status=status_filter,
    )


@router.get("/moderation/comments", summary="Очередь премодерации")
async def moderation_queue(
    service: ServiceDep,
    _: EditorUserDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[ModerationItem]:
    """Комментарии, ждущие решения, с подсказками автоматической проверки."""
    return await service.moderation_queue(limit)


@router.post("/moderation/comments/{comment_id}", summary="Решение модератора")
async def moderate(
    comment_id: UUID,
    payload: ModerationDecision,
    service: ServiceDep,
    moderator: EditorUserDep,
) -> dict[str, str]:
    """Одобряет, отклоняет или помечает комментарий как спам."""
    comment = await service.moderate(comment_id, payload.status, moderator)
    return {"id": str(comment.id), "status": comment.status.value}
