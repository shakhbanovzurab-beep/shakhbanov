"""Результат одной ветви гибридного поиска."""

from dataclasses import dataclass, field
from uuid import UUID

from app.features.search.models import PostChunk


@dataclass(slots=True)
class Branch:
    """Результат одной ветви поиска: порядок материалов и лучшие чанки."""

    order: list[UUID] = field(default_factory=list)
    chunks: dict[UUID, PostChunk] = field(default_factory=dict)
