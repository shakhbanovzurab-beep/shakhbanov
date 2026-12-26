"""Схемы избранного."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.features.posts.schemas import PostCard


class FavoriteItem(BaseModel):
    """Запись избранного: материал и момент сохранения.

    `post` может отсутствовать. Материал снимают с публикации и после того,
    как его сохранили: прежде такая запись просто исчезала из списка, но
    оставалась в счётчике — читатель видел «12 материалов» и одиннадцать
    карточек. Здесь она остаётся видимой и её можно убрать руками.
    """

    post_id: UUID
    added_at: datetime
    post: PostCard | None = None


class FavoriteState(BaseModel):
    """Состояние кнопки «сохранить» для набора материалов.

    Отдельная ручка нужна потому, что страница материала кэшируется для всех
    читателей разом: персональный признак в её ответе сделал бы кэш общим для
    одного человека. Состояние догружается отдельно и только для вошедшего.
    """

    saved: list[UUID]


class FavoriteIds(BaseModel):
    """Список материалов для действия над многими сразу."""

    model_config = ConfigDict(extra="forbid")

    ids: Annotated[list[UUID], Field(min_length=1, max_length=200)]


class FavoriteToggled(BaseModel):
    """Результат сохранения или снятия. Идемпотентен по построению."""

    post_id: UUID
    is_favorite: bool
    # Сколько всего в избранном: счётчик в кабинете обновляется тем же
    # ответом, а не отдельным запросом следом.
    total: int
