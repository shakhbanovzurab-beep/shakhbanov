"""Конфигурация и артефакты рекомендательной системы."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.shared.enums import ColdStartStrategy, RecSurface


class RankingConfig(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Пять весов переранжирования из админки. Активная запись всегда одна."""

    __tablename__ = "ranking_configs"

    is_active: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    name: Mapped[str] = mapped_column(String(120), default="default")

    weight_content_similarity: Mapped[float] = mapped_column(Float, default=0.70)
    weight_reading_history: Mapped[float] = mapped_column(Float, default=0.45)
    weight_freshness: Mapped[float] = mapped_column(Float, default=0.60)
    weight_popularity: Mapped[float] = mapped_column(Float, default=0.30)
    weight_diversity: Mapped[float] = mapped_column(Float, default=0.25)

    cold_start_strategy: Mapped[ColdStartStrategy] = mapped_column(
        default=ColdStartStrategy.POPULAR,
    )
    freshness_half_life_days: Mapped[float] = mapped_column(Float, default=30.0)
    updated_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )

    def normalized_weights(self) -> dict[str, float]:
        """Нормирует веса к сумме 1: админка обещает это пользователю."""
        raw = {
            "content_similarity": self.weight_content_similarity,
            "reading_history": self.weight_reading_history,
            "freshness": self.weight_freshness,
            "popularity": self.weight_popularity,
            "diversity": self.weight_diversity,
        }
        total = sum(raw.values())
        if total <= 0:
            equal = 1.0 / len(raw)
            return dict.fromkeys(raw, equal)
        return {key: value / total for key, value in raw.items()}


class SurfaceConfig(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Включение поверхности выдачи и её измеренный CTR."""

    __tablename__ = "surface_configs"

    surface: Mapped[RecSurface] = mapped_column(unique=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    slot_count: Mapped[int] = mapped_column(Integer, default=4)
    ctr_7d: Mapped[float] = mapped_column(Float, default=0.0)
    impressions_7d: Mapped[int] = mapped_column(Integer, default=0)
    clicks_7d: Mapped[int] = mapped_column(Integer, default=0)


class ModelVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Версия обученной двухбашенной модели и её офлайн-метрики."""

    __tablename__ = "model_versions"
    __table_args__ = (Index("ix_model_versions_active", "is_active", "trained_at"),)

    version: Mapped[str] = mapped_column(String(32), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    embedding_dim: Mapped[int] = mapped_column(Integer, default=256)

    user_tower_path: Mapped[str] = mapped_column(String(512))
    item_tower_path: Mapped[str] = mapped_column(String(512))
    feature_spec: Mapped[dict[str, object] | None] = mapped_column(JSONB, default=None)

    train_samples: Mapped[int] = mapped_column(Integer, default=0)
    train_users: Mapped[int] = mapped_column(Integer, default=0)
    train_items: Mapped[int] = mapped_column(Integer, default=0)
    epochs: Mapped[int] = mapped_column(Integer, default=0)

    # Офлайн-метрики, они же показываются в админке.
    recall_at_10: Mapped[float | None] = mapped_column(Float, default=None)
    ndcg_at_10: Mapped[float | None] = mapped_column(Float, default=None)
    coverage: Mapped[float | None] = mapped_column(Float, default=None)
    train_loss: Mapped[float | None] = mapped_column(Float, default=None)
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    trained_at: Mapped[datetime | None] = mapped_column(default=None)


class RecommendationLog(UUIDPrimaryKeyMixin, Base):
    """Что и кому показали: без этого CTR@k и покрытие каталога не посчитать."""

    __tablename__ = "recommendation_logs"
    __table_args__ = (Index("ix_reclog_created_surface", "created_at", "surface"),)

    created_at: Mapped[datetime] = mapped_column(index=True)
    request_id: Mapped[UUID] = mapped_column(unique=True, index=True)
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )
    anonymous_id: Mapped[str | None] = mapped_column(String(64), default=None)
    surface: Mapped[RecSurface] = mapped_column()
    model_version: Mapped[str] = mapped_column(String(32))
    strategy: Mapped[str] = mapped_column(String(24), default="two_tower")
    post_ids: Mapped[list[str] | None] = mapped_column(JSONB, default=None)
    scores: Mapped[list[float] | None] = mapped_column(JSONB, default=None)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
