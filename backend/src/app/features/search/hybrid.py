"""Гибридная выдача: полнотекстовый и векторный поиск с переранжированием.

Ветви ищут независимо и объединяются рангами, а не оценками: `ts_rank` и
косинусная близость живут в разных шкалах, складывать их нельзя. Ни один слой
не обязателен — при отказе любого выдача просто беднеет, но не пропадает.
"""

import time
from dataclasses import dataclass, field
from uuid import UUID

from opentelemetry import trace
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core import cache
from app.core.config import settings
from app.core.logging import get_logger
from app.core.metrics import observe_search_degraded
from app.features.leo.embeddings import EmbeddingClient, RerankClient
from app.features.posts.models import Post
from app.features.posts.service import PostService
from app.features.search.branch import Branch
from app.features.search.models import PostChunk
from app.features.search.schemas import SearchHit, SearchResponse
from app.features.search.service import SearchService
from app.features.search.vector_branch import VectorBranch
from app.shared.content import excerpt
from app.shared.enums import Locale, PostStatus

log = get_logger(__name__)
tracer = trace.get_tracer(__name__)

SNIPPET_CHARS = 320
# Реранкеру нужен выбор: на одном кандидате уточнять порядок не в чем.
MIN_RERANK_CANDIDATES = 2


@dataclass(slots=True)
class HybridOutcome:
    """Выдача вместе со списком просевших слоёв.

    `degraded` — не украшение: по нему тесты и логи отличают штатную работу от
    работы на аварийном режиме, иначе поломка тихо станет нормой.
    """

    response: SearchResponse
    degraded: list[str] = field(default_factory=list)


class HybridSearch(VectorBranch):
    """Полнотекстовый и семантический поиск, слитые через RRF."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        embeddings: EmbeddingClient | None = None,
        reranker: RerankClient | None = None,
        qdrant: object | None = None,
        redis: object | None = None,
    ) -> None:
        self._session = session
        self._posts = PostService(session)
        self._fulltext = SearchService(session)
        self._embeddings = embeddings or EmbeddingClient()
        self._reranker = reranker or RerankClient()
        self._qdrant = qdrant
        self._redis = redis if redis is not None else cache.client()

    async def search(self, query: str, locale: Locale, limit: int = 8) -> HybridOutcome:
        """Ищет материалы по всем доступным слоям и возвращает лучшие."""
        cleaned = query.strip()
        if not cleaned:
            return HybridOutcome(SearchResponse(query=query, total=0, hits=[]))

        degraded: list[str] = []
        pool = settings.search_candidates_per_branch

        lexical = await self._fulltext_branch(cleaned, locale, pool, degraded)
        semantic = await self._vector_branch(cleaned, locale, pool, degraded)

        if not lexical.order and not semantic.order:
            return HybridOutcome(SearchResponse(query=cleaned, total=0, hits=[]), degraded)

        fused = _reciprocal_rank_fusion([lexical.order, semantic.order], settings.search_rrf_k)
        chunks = {**lexical.chunks, **semantic.chunks}
        ranked = await self._rerank(cleaned, fused, chunks, degraded)

        hits = await self._to_hits(ranked[:limit], chunks, locale)
        observe_search_degraded(degraded)
        log.info(
            "hybrid_search_done",
            query=cleaned[:120],
            lexical=len(lexical.order),
            semantic=len(semantic.order),
            fused=len(fused),
            returned=len(hits),
            degraded=degraded,
        )
        return HybridOutcome(
            SearchResponse(query=cleaned, total=len(hits), hits=hits),
            degraded,
        )

    async def _fulltext_branch(
        self,
        query: str,
        locale: Locale,
        limit: int,
        degraded: list[str],
    ) -> Branch:
        """Полнотекстовая ветвь: точные термины, имена и слаги."""
        started = time.perf_counter()
        with tracer.start_as_current_span("search.fulltext") as span:
            try:
                found = await self._fulltext.search(query, locale, limit)
            except Exception as exc:  # noqa: BLE001 — падение базы не должно ронять ответ
                degraded.append("fulltext")
                log.warning("search_fulltext_degraded", error=str(exc))
                span.set_attribute("degraded", value=True)
                return Branch()
            span.set_attribute("candidates", len(found.hits))
        log.info(
            "search_fulltext",
            candidates=len(found.hits),
            ms=round((time.perf_counter() - started) * 1000),
        )
        return Branch(order=[hit.post.id for hit in found.hits])

    async def _rerank(
        self,
        query: str,
        fused: list[UUID],
        chunks: dict[UUID, PostChunk],
        degraded: list[str],
    ) -> list[UUID]:
        """Уточняет порядок коротким списком кандидатов.

        ANN отбирает кандидатов дёшево и грубо; реранкер смотрит на пары
        «запрос, текст» и расставляет их точнее. Отказ означает лишь то, что
        останется порядок гибрида.
        """
        head = fused[: settings.search_rerank_candidates]
        documents = [chunks[post_id].text for post_id in head if post_id in chunks]
        if len(documents) != len(head) or len(head) < MIN_RERANK_CANDIDATES:
            # Реранкеру нечего читать у материалов, найденных только
            # полнотекстовой ветвью: их чанки могут быть ещё не проиндексированы.
            return fused

        started = time.perf_counter()
        with tracer.start_as_current_span("search.rerank") as span:
            try:
                hits = await self._reranker.rerank(
                    query,
                    documents,
                    top_n=len(documents),
                    model=settings.leo_rerank_model,
                )
            except Exception as exc:  # noqa: BLE001 — провайдер волен упасть как угодно
                degraded.append("reranker")
                log.warning("search_rerank_degraded", error=str(exc))
                span.set_attribute("degraded", value=True)
                return fused
            span.set_attribute("candidates", len(documents))

        ordered = [head[hit.index] for hit in hits if 0 <= hit.index < len(head)]
        log.info(
            "search_rerank",
            candidates=len(documents),
            ms=round((time.perf_counter() - started) * 1000),
        )
        return ordered + [post_id for post_id in fused if post_id not in set(ordered)]

    async def _to_hits(
        self,
        post_ids: list[UUID],
        chunks: dict[UUID, PostChunk],
        locale: Locale,
    ) -> list[SearchHit]:
        """Собирает карточки материалов в порядке выдачи."""
        if not post_ids:
            return []
        rows = await self._session.scalars(
            select(Post)
            .where(Post.id.in_(post_ids), Post.status == PostStatus.PUBLISHED)
            .options(selectinload(Post.translations)),
        )
        by_id = {post.id: post for post in rows}

        hits: list[SearchHit] = []
        for position, post_id in enumerate(post_ids):
            post = by_id.get(post_id)
            if post is None:
                continue
            chunk = chunks.get(post_id)
            translation = post.translation(locale)
            snippet = chunk.text if chunk is not None else (translation.lead if translation else "")
            hits.append(
                SearchHit(
                    post=self._posts.to_card(post, locale),
                    snippet=excerpt(snippet, SNIPPET_CHARS),
                    # Оценка — обратная позиция в выдаче: сравнивать её между
                    # разными запросами бессмысленно, она лишь задаёт порядок.
                    score=round(1.0 / (position + 1), 4),
                ),
            )
        return hits


def _reciprocal_rank_fusion(rankings: list[list[UUID]], k: int) -> list[UUID]:
    """Сливает несколько списков по формуле RRF.

    Складываются ранги, а не оценки: у `ts_rank` и косинусной близости разные
    шкалы, и сумма таких чисел не значит ничего. Константа `k` смягчает вклад
    первых позиций, чтобы одна ветвь не задавила другую целиком.
    """
    scores: dict[UUID, float] = {}
    for ranking in rankings:
        for position, post_id in enumerate(ranking):
            scores[post_id] = scores.get(post_id, 0.0) + 1.0 / (k + position + 1)
    return sorted(scores, key=lambda post_id: -scores[post_id])
