"""Схемы разделов, тегов и серий."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field


class CategoryRead(BaseModel):
    """Раздел блога на языке читателя."""

    id: UUID
    slug: str
    name: str
    description: str | None = None
    accent_color: str | None = None
    post_count: int = 0


class TagRead(BaseModel):
    """Тег с числом материалов."""

    id: UUID
    slug: str
    name: str
    post_count: int = 0


class SeriesRead(BaseModel):
    """Серия материалов."""

    id: UUID
    slug: str
    title: str
    description: str | None = None
    post_count: int = 0
    position: int = 0


class CategoryWrite(BaseModel):
    """Создание или правка раздела из админки."""

    slug: Annotated[str, Field(min_length=1, max_length=140, pattern=r"^[a-z0-9-]+$")]
    name_ru: Annotated[str, Field(min_length=1, max_length=120)]
    name_en: Annotated[str, Field(min_length=1, max_length=120)]
    description_ru: Annotated[str | None, Field(max_length=2000)] = None
    description_en: Annotated[str | None, Field(max_length=2000)] = None
    accent_color: Annotated[str | None, Field(max_length=16)] = None
    position: int = 0
