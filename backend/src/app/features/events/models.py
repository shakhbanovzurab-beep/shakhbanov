"""Поведенческая телеметрия — сырьё для обучения двухбашенной модели."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Uuid,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.shared.enums import DeviceType, EventType, Locale, RecSurface


class BehaviorEvent(UUIDPrimaryKeyMixin, Base):
    """Сырое событие. Пишется потребителем NATS пачками, никогда не обновляется."""

    __tablename__ = "behavior_events"
    __table_args__ = (
        Index("ix_behavior_events_user_time", "user_id", "occurred_at"),
        Index("ix_behavior_events_post_time", "post_id", "occurred_at"),
        Index("ix_behavior_events_type_time", "event_type", "occurred_at"),
        Index("ix_behavior_events_rec_request", "rec_request_id"),
    )

    occurred_at: Mapped[datetime] = mapped_column(index=True)
    event_type: Mapped[EventType] = mapped_column()

    # Пользователь или анонимный посетитель — склеиваются при регистрации.
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        default=None,
    )
    anonymous_id: Mapped[str | None] = mapped_column(String(64), default=None, index=True)
    session_id: Mapped[str] = mapped_column(String(64), index=True, default="")

    post_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"),
        default=None,
    )

    # --- Контекст показа: нужен для честного расчёта CTR по поверхностям ---
    surface: Mapped[RecSurface | None] = mapped_column(default=None)
    rec_request_id: Mapped[UUID | None] = mapped_column(default=None)
    position: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    model_version: Mapped[str | None] = mapped_column(String(32), default=None)

    # --- Признаки вовлечённости ---
    value: Mapped[float | None] = mapped_column(Float, default=None)
    scroll_depth: Mapped[float | None] = mapped_column(Float, default=None)
    dwell_seconds: Mapped[int | None] = mapped_column(Integer, default=None)

    # --- Контекст читателя ---
    locale: Mapped[Locale | None] = mapped_column(default=None)
    country: Mapped[str | None] = mapped_column(String(2), default=None)
    region: Mapped[str | None] = mapped_column(String(64), default=None)
    device_type: Mapped[DeviceType] = mapped_column(default=DeviceType.UNKNOWN)
    os_family: Mapped[str | None] = mapped_column(String(32), default=None)
    browser_family: Mapped[str | None] = mapped_column(String(32), default=None)
    referrer_host: Mapped[str | None] = mapped_column(String(160), default=None)
    utm_source: Mapped[str | None] = mapped_column(String(80), default=None)

    payload: Mapped[dict[str, object] | None] = mapped_column(JSONB, default=None)


class UserPostInteraction(TimestampMixin, Base):
    """Свёртка событий в пару «пользователь × материал» — вход item-части выборки.

    Обновляется инкрементально фоновой задачей: обучению нужна не лента событий,
    а итоговое состояние взаимодействия.
    """

    __tablename__ = "user_post_interactions"
    __table_args__ = (
        Index("ix_upi_user_last", "user_id", "last_interaction_at"),
        Index("ix_upi_post", "post_id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    post_id: Mapped[UUID] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"),
        primary_key=True,
    )

    impressions: Mapped[int] = mapped_column(Integer, default=0)
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    views: Mapped[int] = mapped_column(Integer, default=0)

    # Процент дочитываемости — сильнейший неявный сигнал качества.
    max_scroll_depth: Mapped[float] = mapped_column(Float, default=0.0)
    total_dwell_seconds: Mapped[int] = mapped_column(Integer, default=0)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)

    # Явные сигналы.
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    notes_count: Mapped[int] = mapped_column(SmallInteger, default=0)
    comments_count: Mapped[int] = mapped_column(SmallInteger, default=0)
    reaction_emoji: Mapped[str | None] = mapped_column(String(16), default=None)
    shared: Mapped[bool] = mapped_column(Boolean, default=False)
    asked_leo: Mapped[bool] = mapped_column(Boolean, default=False)

    # С кем читатель дискутировал под этим материалом.
    replied_to_user_ids: Mapped[list[UUID] | None] = mapped_column(ARRAY(Uuid), default=None)
    discussion_partners: Mapped[int] = mapped_column(SmallInteger, default=0)

    first_interaction_at: Mapped[datetime | None] = mapped_column(default=None)
    last_interaction_at: Mapped[datetime | None] = mapped_column(default=None, index=True)

    # Целевая переменная обучения: взвешенная сумма сигналов, [0, 1].
    engagement_score: Mapped[float] = mapped_column(Float, default=0.0)


class UserProfileFeature(TimestampMixin, Base):
    """Агрегированный профиль читателя — вход user-башни."""

    __tablename__ = "user_profile_features"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )

    total_views: Mapped[int] = mapped_column(BigInteger, default=0)
    total_completions: Mapped[int] = mapped_column(Integer, default=0)
    avg_completion_rate: Mapped[float] = mapped_column(Float, default=0.0)
    avg_dwell_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    avg_reading_time_pref: Mapped[float] = mapped_column(Float, default=0.0)
    difficulty_pref: Mapped[float] = mapped_column(Float, default=3.0)

    favorites_count: Mapped[int] = mapped_column(Integer, default=0)
    notes_count: Mapped[int] = mapped_column(Integer, default=0)
    comments_count: Mapped[int] = mapped_column(Integer, default=0)
    reactions_count: Mapped[int] = mapped_column(Integer, default=0)
    leo_questions_count: Mapped[int] = mapped_column(Integer, default=0)

    # Веса разделов и тегов: {category_slug: affinity}.
    category_affinity: Mapped[dict[str, float] | None] = mapped_column(JSONB, default=None)
    tag_affinity: Mapped[dict[str, float] | None] = mapped_column(JSONB, default=None)
    reaction_histogram: Mapped[dict[str, int] | None] = mapped_column(JSONB, default=None)

    # Контекст: страна, устройство, язык, часы активности (24 корзины).
    top_country: Mapped[str | None] = mapped_column(String(2), default=None)
    top_device: Mapped[DeviceType] = mapped_column(default=DeviceType.UNKNOWN)
    reading_locale: Mapped[Locale] = mapped_column(default=Locale.RU)
    active_hours: Mapped[list[float] | None] = mapped_column(ARRAY(Float), default=None)

    # Последние N материалов — вход последовательной части user-башни.
    recent_post_ids: Mapped[list[UUID] | None] = mapped_column(ARRAY(Uuid), default=None)

    computed_at: Mapped[datetime | None] = mapped_column(default=None, index=True)
