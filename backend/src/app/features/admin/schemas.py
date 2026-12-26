"""Схемы админки: дашборд, KPI и очереди."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Trend = Literal["up", "down", "flat"]


class Kpi(BaseModel):
    """Плитка ключевого показателя."""

    key: str
    label: str
    value: str
    delta: str
    note: str
    trend: Trend


class ChartPoint(BaseModel):
    """Точка графика просмотров."""

    day: date
    value: int


class HealthMetric(BaseModel):
    """Строка блока «Здоровье системы»."""

    label: str
    value: str
    ratio: float


class QueueItem(BaseModel):
    """Строка списка задач, требующих внимания."""

    text: str
    meta: str
    route: str
    is_urgent: bool = False


class TopPost(BaseModel):
    """Строка топа материалов."""

    position: int
    title: str
    slug: str
    views: int
    completion_rate: float


class DashboardRead(BaseModel):
    """Всё, что показывает главный экран админки."""

    kpis: list[Kpi]
    chart: list[ChartPoint] = Field(default_factory=list)
    health: list[HealthMetric] = Field(default_factory=list)
    queue: list[QueueItem] = Field(default_factory=list)
    top_posts: list[TopPost] = Field(default_factory=list)


class PostRow(BaseModel):
    """Строка списка материалов в админке."""

    id: UUID
    title: str
    slug: str
    category: str | None = None
    status: str
    views: int
    published_at: date | None = None


class PostCounters(BaseModel):
    """Счётчики вкладок списка материалов."""

    all: int
    published: int
    draft: int
    scheduled: int
