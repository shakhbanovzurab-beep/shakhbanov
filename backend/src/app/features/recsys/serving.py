"""Сервинг рекомендаций: вектор читателя, ANN-поиск и переранжирование.

torch здесь не нужен: user-башня исполняется через onnxruntime, эмбеддинги
материалов заранее лежат в Qdrant.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from math import exp, log
from pathlib import Path
from typing import Final
from uuid import UUID

import numpy as np
import onnxruntime as ort

from app.features.posts.models import Post
from app.features.recsys.features import MAX_HISTORY, UserFeatures
from app.features.recsys.schemas import RecReason

_SESSION_OPTIONS: Final = ort.SessionOptions()
_SESSION_OPTIONS.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
_SESSION_OPTIONS.intra_op_num_threads = 1


@dataclass(frozen=True, slots=True)
class Candidate:
    """Кандидат выдачи с покомпонентными оценками."""

    post: Post
    similarity: float
    history_affinity: float
    freshness: float
    popularity: float

    def base_score(self, weights: dict[str, float]) -> float:
        """Линейная свёртка четырёх компонент; разнообразие применяется позже."""
        return (
            weights["content_similarity"] * self.similarity
            + weights["reading_history"] * self.history_affinity
            + weights["freshness"] * self.freshness
            + weights["popularity"] * self.popularity
        )


class UserTowerRunner:
    """Исполняет ONNX-граф user-башни."""

    def __init__(self, model_path: Path) -> None:
        self._session = ort.InferenceSession(
            str(model_path),
            sess_options=_SESSION_OPTIONS,
            providers=["CPUExecutionProvider"],
        )

    def embed(self, features: UserFeatures) -> list[float]:
        """Считает вектор читателя по его признакам и истории."""
        dense = np.asarray([features.values], dtype=np.float32)
        history = np.zeros((1, MAX_HISTORY), dtype=np.int64)
        for index, item_id in enumerate(features.history_item_ids[:MAX_HISTORY]):
            history[0, index] = item_id
        outputs = self._session.run(None, {"dense": dense, "history": history})
        return [float(value) for value in outputs[0][0]]


def freshness_score(published_at: datetime | None, half_life_days: float) -> float:
    """Экспоненциальное затухание свежести с заданным периодом полураспада."""
    if published_at is None or half_life_days <= 0:
        return 0.0
    age_days = (datetime.now(UTC) - published_at).total_seconds() / 86_400.0
    return exp(-log(2.0) * max(0.0, age_days) / half_life_days)


def popularity_score(views: int, ceiling: int = 200_000) -> float:
    """Логарифмическая шкала популярности: хвост не должен забивать выдачу."""
    if views <= 0:
        return 0.0
    return min(1.0, log(1 + views) / log(1 + ceiling))


def history_affinity(post: Post, category_affinity: dict[str, float]) -> float:
    """Насколько раздел материала близок прошлому чтению читателя."""
    if post.category is None or not category_affinity:
        return 0.0
    return max(0.0, min(1.0, category_affinity.get(post.category.slug, 0.0)))


def _cosine(left: list[float], right: list[float]) -> float:
    """Косинус между уже нормированными векторами."""
    if not left or not right or len(left) != len(right):
        return 0.0
    return float(np.dot(np.asarray(left), np.asarray(right)))


def rerank_with_mmr(
    candidates: list[Candidate],
    weights: dict[str, float],
    embeddings: dict[UUID, list[float]],
    limit: int,
) -> list[tuple[Candidate, float]]:
    """Maximal Marginal Relevance: баланс релевантности и разнообразия.

    Вес разнообразия из админки задаёт, насколько сильно штрафуется похожесть
    кандидата на уже отобранные материалы.
    """
    diversity = weights.get("diversity", 0.0)
    pool = sorted(candidates, key=lambda c: c.base_score(weights), reverse=True)
    selected: list[tuple[Candidate, float]] = []
    seen_categories: set[str] = set()

    while pool and len(selected) < limit:
        best_index, best_value = 0, float("-inf")
        for index, candidate in enumerate(pool):
            relevance = candidate.base_score(weights)
            penalty = 0.0
            if selected and diversity > 0.0:
                own = embeddings.get(candidate.post.id, [])
                similarities = [
                    _cosine(own, embeddings.get(chosen.post.id, []))
                    for chosen, _ in selected
                ]
                penalty = diversity * max(similarities) if similarities else 0.0
                slug = candidate.post.category.slug if candidate.post.category else ""
                if slug and slug in seen_categories:
                    penalty += diversity * 0.25
            value = relevance - penalty
            if value > best_value:
                best_index, best_value = index, value
        chosen = pool.pop(best_index)
        if chosen.post.category is not None:
            seen_categories.add(chosen.post.category.slug)
        selected.append((chosen, round(max(0.0, best_value), 6)))
    return selected


def explain(candidate: Candidate, weights: dict[str, float]) -> RecReason:
    """Почему материал попал в выдачу: слагаемое с наибольшим вкладом."""
    parts = {
        RecReason.SIMILAR_TO_READ: weights["content_similarity"] * candidate.similarity,
        RecReason.YOUR_SECTION: weights["reading_history"] * candidate.history_affinity,
        RecReason.FRESH: weights["freshness"] * candidate.freshness,
        RecReason.POPULAR: weights["popularity"] * candidate.popularity,
    }
    return max(parts, key=lambda key: parts[key])
