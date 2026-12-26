"""Эндпоинты реакций."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.deps import CurrentUserDep, OptionalUserDep, SessionDep
from app.features.reactions.service import DEFAULT_EMOJI, ReactionService

router = APIRouter(tags=["reactions"])


class ReactionRequest(BaseModel):
    """Реакция читателя."""

    emoji: Annotated[str, Field(min_length=1, max_length=8)]


class ReactionsRead(BaseModel):
    """Сводка реакций материала."""

    counts: dict[str, int]
    # Список, а не одна строка: реакций у читателя может быть несколько.
    my_reactions: list[str] = Field(default_factory=list)
    default_emoji: list[str] = Field(default_factory=lambda: list(DEFAULT_EMOJI))


def get_service(session: SessionDep) -> ReactionService:
    """Зависимость: сервис реакций на сессии запроса."""
    return ReactionService(session)


ServiceDep = Annotated[ReactionService, Depends(get_service)]


@router.get("/posts/{post_id}/reactions", summary="Реакции материала")
async def list_reactions(
    post_id: UUID,
    service: ServiceDep,
    user: OptionalUserDep,
) -> ReactionsRead:
    """Счётчики реакций и те, что поставил текущий читатель."""
    return ReactionsRead(
        counts=await service.counts(post_id),
        my_reactions=await service.my_reactions(user.id, post_id) if user else [],
    )


@router.put("/posts/{post_id}/reactions", summary="Поставить или снять реакцию")
async def set_reaction(
    post_id: UUID,
    payload: ReactionRequest,
    service: ServiceDep,
    user: CurrentUserDep,
) -> ReactionsRead:
    """Повторное нажатие той же реакции снимает её; соседние не трогает."""
    mine = await service.toggle(user.id, post_id, payload.emoji)
    return ReactionsRead(counts=await service.counts(post_id), my_reactions=mine)
