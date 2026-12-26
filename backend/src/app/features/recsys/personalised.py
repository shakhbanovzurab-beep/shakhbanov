"""Персональная выдача моделью: башня пользователя, кандидаты из Qdrant и пересортировка."""

from pathlib import Path
from uuid import UUID

from qdrant_client.models import FieldCondition, Filter, MatchValue

from app.core.config import settings
from app.core.vectors import POSTS_COLLECTION, get_qdrant
from app.features.events.models import UserProfileFeature
from app.features.posts.repository import PostRepository
from app.features.posts.service import PostService
from app.features.recsys.features import FeatureEncoder
from app.features.recsys.models import ModelVersion, RankingConfig
from app.features.recsys.schemas import RecommendationItem
from app.features.recsys.serving import (
    Candidate,
    UserTowerRunner,
    explain,
    freshness_score,
    history_affinity,
    popularity_score,
    rerank_with_mmr,
)
from app.shared.enums import Locale

_runner_cache: dict[str, UserTowerRunner] = {}


def _as_vector(raw: object) -> list[float]:
    """Приводит вектор из ответа Qdrant к плоскому списку чисел.

    Точка может нести именованные векторы или не нести их вовсе,
    поэтому разбираем ответ, а не полагаемся на один тип.
    """
    if isinstance(raw, list):
        return [float(value) for value in raw if isinstance(value, (int, float))]
    return []


class PersonalisedRanking:
    """Выдача по двухбашенной модели: вектор читателя против векторов материалов."""

    _posts: PostRepository
    _post_service: PostService

    async def _personalised(
        self,
        *,
        model: ModelVersion,
        config: RankingConfig,
        profile: UserProfileFeature,
        locale: Locale,
        slots: int,
        exclude: list[UUID] | None,
    ) -> tuple[list[RecommendationItem], str]:
        """Двухбашенная выдача: ANN-отбор кандидатов и переранжирование."""
        encoder = FeatureEncoder(**self._vocabularies(model))
        runner = self._runner(model)
        user_vector = runner.embed(encoder.encode_user(profile))

        blocked = set(exclude or []) | set(profile.recent_post_ids or [])
        hits = await get_qdrant().query_points(
            collection_name=POSTS_COLLECTION,
            query=user_vector,
            limit=settings.recsys_candidate_pool,
            with_vectors=True,
            query_filter=Filter(
                must=[
                    FieldCondition(key="is_published", match=MatchValue(value=True)),
                    FieldCondition(key="locales", match=MatchValue(value=locale.value)),
                ],
            ),
        )

        scored = [(UUID(str(point.id)), float(point.score or 0.0)) for point in hits.points]
        embeddings = {UUID(str(point.id)): _as_vector(point.vector) for point in hits.points}
        candidate_ids = [pid for pid, _ in scored if pid not in blocked]
        posts = {post.id: post for post in await self._posts.list_by_ids(candidate_ids, locale)}

        affinity = profile.category_affinity or {}
        candidates = [
            Candidate(
                post=posts[pid],
                similarity=max(0.0, min(1.0, (similarity + 1.0) / 2.0)),
                history_affinity=history_affinity(posts[pid], affinity),
                freshness=freshness_score(
                    posts[pid].published_at,
                    config.freshness_half_life_days,
                ),
                popularity=popularity_score(posts[pid].stats.views if posts[pid].stats else 0),
            )
            for pid, similarity in scored
            if pid in posts
        ]

        weights = config.normalized_weights()
        ranked = rerank_with_mmr(candidates, weights, embeddings, slots)
        return [
            RecommendationItem(
                post=self._post_service.to_card(candidate.post, locale),
                score=score,
                position=index,
                reason=explain(candidate, weights),
            )
            for index, (candidate, score) in enumerate(ranked)
        ], "two_tower"

    @staticmethod
    def _vocabularies(model: ModelVersion) -> dict[str, dict[str, int]]:
        """Достаёт словари кодирования, сохранённые вместе с версией модели.

        Сервинг обязан кодировать признаки ровно так же, как обучение,
        поэтому словари едут вместе с весами, а не собираются заново.
        """
        spec = model.feature_spec or {}

        def read(key: str) -> dict[str, int]:
            raw = spec.get(key)
            if not isinstance(raw, dict):
                return {}
            return {str(name): int(index) for name, index in raw.items()}

        return {
            "category_vocab": read("category_vocab"),
            "tag_vocab": read("tag_vocab"),
            "post_vocab": read("post_vocab"),
        }

    @staticmethod
    def _runner(model: ModelVersion) -> UserTowerRunner:
        """Кэширует ONNX-сессию: её создание дороже самого инференса."""
        runner = _runner_cache.get(model.version)
        if runner is None:
            runner = UserTowerRunner(Path(model.user_tower_path))
            _runner_cache[model.version] = runner
        return runner
