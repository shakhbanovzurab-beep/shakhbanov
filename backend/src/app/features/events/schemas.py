"""Схемы приёма поведенческих событий."""

from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.shared.enums import EventType, RecSurface

MAX_BATCH_SIZE = 50
# Насколько метка времени клиента может расходиться с серверной. Часы в
# браузере идут как угодно, поэтому небольшое расхождение — норма; всё, что
# дальше, — либо сбитые часы, либо попытка переписать историю: событиями
# кормится и ранжирование, и обучающая выборка рекомендателя.
MAX_CLOCK_SKEW = timedelta(minutes=5)


class EventIn(BaseModel):
    """Одно событие от клиента.

    Контекст читателя (страна, устройство, язык) сервер добавляет сам:
    клиенту эти поля не доверяем.
    """

    event_type: EventType
    post_id: UUID | None = None
    occurred_at: datetime | None = None

    surface: RecSurface | None = None
    rec_request_id: UUID | None = None
    position: Annotated[int | None, Field(ge=0, le=200)] = None

    value: Annotated[float | None, Field(ge=0.0, le=1_000_000.0)] = None
    scroll_depth: Annotated[float | None, Field(ge=0.0, le=1.0)] = None
    dwell_seconds: Annotated[int | None, Field(ge=0, le=86_400)] = None

    payload: dict[str, str | int | float | bool] | None = None

    @field_validator("occurred_at")
    @classmethod
    def _within_clock_skew(cls, value: datetime | None) -> datetime | None:
        """Отбрасывает метку времени, ушедшую далеко от серверной."""
        if value is None:
            return None
        moment = value if value.tzinfo else value.replace(tzinfo=UTC)
        now = datetime.now(UTC)
        if abs(moment - now) > MAX_CLOCK_SKEW:
            # Не ошибка запроса: клиент не виноват в своих часах. Время
            # проставит сервер.
            return None
        return moment


class EventBatch(BaseModel):
    """Пачка событий: клиент копит их и шлёт одним запросом."""

    events: Annotated[list[EventIn], Field(min_length=1, max_length=MAX_BATCH_SIZE)]


class EventAccepted(BaseModel):
    """Подтверждение приёма."""

    accepted: int
    anonymous_id: str
