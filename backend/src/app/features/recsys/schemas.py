"""Схемы рекомендательной выдачи и её настройки."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.features.posts.schemas import PostCard
from app.shared.enums import ColdStartStrategy, RecSurface


class RecReason(StrEnum):
    """Почему материал попал в выдачу — кодом, а не фразой.

    Фразу на языке читателя подбирает тот, кто её показывает: строка на одном
    языке в ответе API уезжала бы в английскую версию по-русски.
    """

    SIMILAR_TO_READ = "similar_to_read"
    YOUR_SECTION = "your_section"
    FRESH = "fresh"
    POPULAR = "popular"
    SIMILAR = "similar"


class RecommendationItem(BaseModel):
    """Карточка выдачи вместе с её оценкой и позицией."""

    post: PostCard
    score: float
    position: int
    reason: RecReason | None = None


class RecommendationResponse(BaseModel):
    """Ответ рекомендателя. `request_id` возвращается клиентом в событиях показа."""

    request_id: UUID
    surface: RecSurface
    strategy: str
    model_version: str
    items: list[RecommendationItem]


class RankingWeights(BaseModel):
    """Пять весов переранжирования, как на экране админки."""

    content_similarity: Annotated[float, Field(ge=0.0, le=1.0)] = 0.70
    reading_history: Annotated[float, Field(ge=0.0, le=1.0)] = 0.45
    freshness: Annotated[float, Field(ge=0.0, le=1.0)] = 0.60
    popularity: Annotated[float, Field(ge=0.0, le=1.0)] = 0.30
    diversity: Annotated[float, Field(ge=0.0, le=1.0)] = 0.25


class RankingConfigRead(RankingWeights):
    """Активная конфигурация ранжирования."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    cold_start_strategy: ColdStartStrategy
    freshness_half_life_days: float
    updated_at: datetime


class RankingConfigUpdate(BaseModel):
    """Правка весов из админки; сумма нормируется на стороне сервера."""

    content_similarity: Annotated[float | None, Field(ge=0.0, le=1.0)] = None
    reading_history: Annotated[float | None, Field(ge=0.0, le=1.0)] = None
    freshness: Annotated[float | None, Field(ge=0.0, le=1.0)] = None
    popularity: Annotated[float | None, Field(ge=0.0, le=1.0)] = None
    diversity: Annotated[float | None, Field(ge=0.0, le=1.0)] = None
    cold_start_strategy: ColdStartStrategy | None = None
    freshness_half_life_days: Annotated[float | None, Field(gt=0.0, le=365.0)] = None


class SurfaceRead(BaseModel):
    """Поверхность выдачи с измеренным CTR."""

    model_config = ConfigDict(from_attributes=True)

    surface: RecSurface
    is_enabled: bool
    slot_count: int
    ctr_7d: float
    impressions_7d: int
    clicks_7d: int


class SurfaceUpdate(BaseModel):
    """Включение поверхности и число слотов."""

    is_enabled: bool | None = None
    slot_count: Annotated[int | None, Field(ge=1, le=24)] = None


class ModelVersionRead(BaseModel):
    """Версия модели и её офлайн-метрики."""

    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    id: UUID
    version: str
    is_active: bool
    embedding_dim: int
    train_samples: int
    train_users: int
    train_items: int
    epochs: int
    recall_at_10: float | None = None
    ndcg_at_10: float | None = None
    coverage: float | None = None
    train_loss: float | None = None
    trained_at: datetime | None = None


class QualityMetrics(BaseModel):
    """Метрики качества выдачи для дашборда админки."""

    ctr_at_4: float
    transition_completion_rate: float
    catalog_coverage: float
    repeat_rate: float
    window_days: int = 7
