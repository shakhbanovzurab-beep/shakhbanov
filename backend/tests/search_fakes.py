"""Заглушки семантического слоя: тесты не ходят в сеть и не поднимают Qdrant.

Эмбеддинги здесь настоящей моделью не считаются, но и случайными не являются:
вектор строится по тематическим словарям, поэтому «машинное обучение» и
«матричные разложения» оказываются близки, а «сезонность» — далеко. Без этого
проверить смысловой поиск было бы нечем.
"""

import math
import re
from dataclasses import dataclass, field
from typing import Any

from app.features.leo.embeddings import EmbeddingClient, RerankClient, RerankHit

# Темы блога и корни слов, которые к ним относятся. Синонимы делят измерение —
# ровно это и делает поиск смысловым, а не подстрочным.
TOPICS: dict[str, tuple[str, ...]] = {
    "ml": ("машин", "обучен", "модел", "признак", "svd", "разложен", "матрич", "эмбеддинг"),
    "stats": ("p-value", "гипотез", "значим", "статистик", "выборк", "довер"),
    "series": ("сезон", "ряд", "тренд", "stl", "периодич", "лаг"),
    "infra": ("docker", "контейнер", "деплой", "образ", "сборк"),
    "db": ("postgres", "индекс", "запрос", "таблиц", "скан"),
}
_DIMENSIONS = sorted(TOPICS)
_WORD_RE = re.compile(r"\w+", re.UNICODE)


def topic_vector(text: str) -> list[float]:
    """Нормированный вектор текста по темам блога."""
    words = [w.lower() for w in _WORD_RE.findall(text)]
    raw = [
        float(sum(1 for word in words for root in TOPICS[topic] if word.startswith(root)))
        for topic in _DIMENSIONS
    ]
    # Ненулевая добавка не даёт вектору выродиться на тексте без тем: Qdrant
    # не принимает нулевые векторы при косинусной метрике.
    raw.append(0.5)
    norm = math.sqrt(sum(value * value for value in raw)) or 1.0
    return [value / norm for value in raw]


class FakeEmbeddings(EmbeddingClient):
    """Эмбеддер по тематическим словарям; при `fail=True` изображает отказ."""

    def __init__(self, *, fail: bool = False) -> None:
        super().__init__()
        self.fail = fail
        self.calls: list[list[str]] = []

    async def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        """Возвращает векторы в порядке переданных текстов."""
        del model
        if self.fail:
            raise RuntimeError("эмбеддинги недоступны")
        self.calls.append(list(texts))
        return [topic_vector(text) for text in texts]


class FakeReranker(RerankClient):
    """Реранкер по доле общих слов; при `fail=True` изображает отказ."""

    def __init__(self, *, fail: bool = False) -> None:
        super().__init__()
        self.fail = fail
        self.calls: list[tuple[str, int]] = []

    async def rerank(
        self,
        query: str,
        documents: list[str],
        *,
        top_n: int | None = None,
        model: str | None = None,
    ) -> list[RerankHit]:
        """Расставляет документы по близости тем и пересечению слов."""
        del model
        if self.fail:
            raise RuntimeError("реранкер недоступен")
        self.calls.append((query, len(documents)))

        wanted = topic_vector(query)
        scored = [
            RerankHit(index=index, score=_cosine(wanted, topic_vector(doc)))
            for index, doc in enumerate(documents)
        ]
        scored.sort(key=lambda hit: -hit.score)
        return scored[: top_n or len(scored)]


@dataclass(slots=True)
class _Point:
    """Точка в памяти: вектор и полезная нагрузка."""

    vector: list[float]
    payload: dict[str, Any]


@dataclass(slots=True)
class _Hit:
    """Найденная точка в форме, которую отдаёт клиент Qdrant."""

    id: str
    score: float
    payload: dict[str, Any]


@dataclass(slots=True)
class _Response:
    """Ответ query_points."""

    points: list[_Hit]


@dataclass(slots=True)
class FakeQdrant:
    """Векторное хранилище в памяти с поддержкой фильтра по полям payload."""

    points: dict[str, _Point] = field(default_factory=dict)
    fail: bool = False
    upserts: int = 0

    async def upsert(self, *, collection_name: str, points: list[Any], wait: bool = True) -> None:
        """Кладёт точки, перезаписывая совпавшие по идентификатору."""
        del collection_name, wait
        if self.fail:
            raise RuntimeError("Qdrant недоступен")
        self.upserts += 1
        for point in points:
            self.points[str(point.id)] = _Point(
                vector=list(point.vector),
                payload=dict(point.payload or {}),
            )

    async def delete(
        self,
        *,
        collection_name: str,
        points_selector: Any,
        wait: bool = True,
    ) -> None:
        """Удаляет точки по списку идентификаторов."""
        del collection_name, wait
        if self.fail:
            raise RuntimeError("Qdrant недоступен")
        if isinstance(points_selector, list):
            for point_id in points_selector:
                self.points.pop(str(point_id), None)

    async def query_points(
        self,
        *,
        collection_name: str,
        query: list[float],
        limit: int = 10,
        with_payload: bool = True,
        query_filter: Any = None,
    ) -> _Response:
        """Косинусный поиск с обязательными условиями по payload."""
        del collection_name, with_payload
        if self.fail:
            raise RuntimeError("Qdrant недоступен")

        wanted = _conditions(query_filter)
        hits = [
            _Hit(id=point_id, score=_cosine(query, point.vector), payload=dict(point.payload))
            for point_id, point in self.points.items()
            if all(point.payload.get(key) == value for key, value in wanted.items())
        ]
        hits.sort(key=lambda hit: -hit.score)
        return _Response(points=hits[:limit])


def _conditions(query_filter: Any) -> dict[str, Any]:
    """Разбирает Filter Qdrant в набор пар «поле, значение»."""
    if query_filter is None:
        return {}
    return {
        condition.key: condition.match.value
        for condition in (getattr(query_filter, "must", None) or [])
        if getattr(condition, "match", None) is not None
    }


def _cosine(left: list[float], right: list[float]) -> float:
    """Косинусная близость двух векторов одинаковой длины."""
    if len(left) != len(right):
        return 0.0
    return sum(a * b for a, b in zip(left, right, strict=True))


@dataclass(slots=True)
class FakeRedis:
    """Кэш в памяти: тесты не поднимают Redis."""

    values: dict[str, str] = field(default_factory=dict)
    fail: bool = False

    async def get(self, key: str) -> str | None:
        """Читает значение; при `fail=True` изображает отказ кэша."""
        if self.fail:
            raise RuntimeError("Redis недоступен")
        return self.values.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        """Пишет значение; при `fail=True` изображает отказ кэша."""
        del ex
        if self.fail:
            raise RuntimeError("Redis недоступен")
        self.values[key] = value
