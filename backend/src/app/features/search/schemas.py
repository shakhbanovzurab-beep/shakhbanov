"""Схемы поиска."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field

from app.features.posts.schemas import PostCard


class SearchHit(BaseModel):
    """Найденный материал с подсвеченным фрагментом."""

    post: PostCard
    snippet: str
    score: float


class SearchResponse(BaseModel):
    """Результаты поиска."""

    query: str
    total: int
    hits: list[SearchHit]
    suggestions: list[str] = Field(default_factory=list)


class PaletteAction(BaseModel):
    """Действие командной палитры."""

    key: str
    label: str
    hint: str | None = None


class PaletteResponse(BaseModel):
    """Ответ командной палитры: материалы, разделы и действия."""

    posts: list[PostCard] = Field(default_factory=list)
    categories: list[dict[str, str]] = Field(default_factory=list)
    actions: list[PaletteAction] = Field(default_factory=list)


class SearchQuery(BaseModel):
    """Параметры поискового запроса."""

    q: Annotated[str, Field(min_length=1, max_length=200)]
    category: UUID | None = None
