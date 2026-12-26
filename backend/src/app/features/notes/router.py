"""Эндпоинты заметок."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.deps import CurrentUserDep, SessionDep
from app.core.pagination import CursorPage, CursorQuery
from app.core.ratelimit import ReadRateLimit, WriteRateLimit
from app.features.notes.schemas import (
    NoteCreate,
    NoteCreated,
    NoteIds,
    NoteRead,
    NoteUpdate,
)
from app.features.notes.service import (
    DEFAULT_PAGE,
    MAX_PAGE,
    MAX_QUERY_CHARS,
    NoteService,
)
from app.shared.context import ContextDep

router = APIRouter(prefix="/notes", tags=["notes"], dependencies=[ReadRateLimit])


def get_service(session: SessionDep) -> NoteService:
    """Зависимость: сервис заметок на сессии запроса."""
    return NoteService(session)


ServiceDep = Annotated[NoteService, Depends(get_service)]
SearchQuery = Annotated[str | None, Query(max_length=MAX_QUERY_CHARS, description="Поиск")]


@router.get("/", summary="Мои заметки")
async def list_notes(
    *,
    service: ServiceDep,
    ctx: ContextDep,
    user: CurrentUserDep,
    cursor: CursorQuery = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = DEFAULT_PAGE,
    q: SearchQuery = None,
    post_id: Annotated[UUID | None, Query(description="Только по этому материалу")] = None,
) -> CursorPage[NoteRead]:
    """Сохранённые фрагменты со ссылкой на материал-источник."""
    return await service.list_for_user(
        user.id,
        ctx.locale,
        limit=limit,
        cursor=cursor,
        query=q,
        post_id=post_id,
    )


@router.get("/count", summary="Сколько у меня заметок")
async def count_notes(service: ServiceDep, user: CurrentUserDep) -> dict[str, int]:
    """Общее число заметок: счётчик рядом с названием раздела."""
    return {"total": await service.count_for_user(user.id)}


@router.post(
    "/",
    status_code=status.HTTP_201_CREATED,
    summary="Сохранить фрагмент",
    dependencies=[WriteRateLimit],
)
async def create_note(
    payload: NoteCreate,
    service: ServiceDep,
    user: CurrentUserDep,
) -> NoteCreated:
    """Сохраняет выделенный в статье фрагмент. Повтор не создаёт дубля."""
    note, duplicate = await service.create(user.id, payload)
    return NoteCreated(id=note.id, duplicate=duplicate)


@router.patch("/{note_id}", summary="Правка заметки", dependencies=[WriteRateLimit])
async def update_note(
    note_id: UUID,
    payload: NoteUpdate,
    service: ServiceDep,
    ctx: ContextDep,
    user: CurrentUserDep,
) -> NoteRead:
    """Меняет свою приписку к заметке. Цитата остаётся неизменной."""
    await service.update(user.id, note_id, payload)
    return await service.one_for_user(user.id, note_id, ctx.locale)


@router.post("/delete", summary="Удалить несколько заметок", dependencies=[WriteRateLimit])
async def delete_notes(
    payload: NoteIds,
    service: ServiceDep,
    user: CurrentUserDep,
) -> dict[str, int]:
    """Удаляет свои заметки списком. Чужие идентификаторы игнорируются."""
    return {"removed": await service.delete_many(user.id, payload.ids)}


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Удалить заметку")
async def delete_note(note_id: UUID, service: ServiceDep, user: CurrentUserDep) -> None:
    """Удаляет заметку читателя."""
    await service.delete(user.id, note_id)
