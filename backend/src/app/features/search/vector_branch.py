"""Векторная ветвь гибридного поиска: ближайшие чанки в Qdrant и их материалы."""

import time
from uuid import UUID

from opentelemetry import trace
from qdrant_client.models import FieldCondition, Filter, MatchValue
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.core.vectors import POST_CHUNKS_COLLECTION, get_qdrant
from app.features.search.branch import Branch
from app.features.search.models import PostChunk
from app.features.search.query_vectors import QueryVectors
from app.shared.enums import Locale

log = get_logger(__name__)
tracer = trace.get_tracer(__name__)


class VectorBranch(QueryVectors):
    """Ищет по смыслу: вектор запроса против векторов чанков."""

    _session: AsyncSession
    _qdrant: object | None

    async def _vector_branch(
        self,
        query: str,
        locale: Locale,
        limit: int,
        degraded: list[str],
    ) -> Branch:
        """Векторная ветвь: синонимы и перефразировки, которых нет в тексте."""
        if not settings.search_semantic_enabled:
            return Branch()

        started = time.perf_counter()
        with tracer.start_as_current_span("search.vector") as span:
            vector = await self._embed_query(query, degraded)
            if vector is None:
                span.set_attribute("degraded", value=True)
                return Branch()
            try:
                found = await self._query_points(vector, locale, limit)
            except Exception as exc:  # noqa: BLE001 — Qdrant волен быть недоступен
                degraded.append("vector")
                log.warning("search_vector_degraded", error=str(exc))
                span.set_attribute("degraded", value=True)
                return Branch()
            span.set_attribute("candidates", len(found))

        branch = await self._resolve_chunks(found, locale)
        log.info(
            "search_vector",
            candidates=len(found),
            posts=len(branch.order),
            ms=round((time.perf_counter() - started) * 1000),
        )
        return branch

    async def _query_points(
        self,
        vector: list[float],
        locale: Locale,
        limit: int,
    ) -> list[tuple[UUID, int]]:
        """Спрашивает Qdrant и отдаёт пары «материал, позиция чанка»."""
        client = self._qdrant if self._qdrant is not None else get_qdrant()
        response = await client.query_points(  # type: ignore[attr-defined]
            collection_name=POST_CHUNKS_COLLECTION,
            query=vector,
            limit=limit,
            with_payload=True,
            # Черновик не должен всплыть в ответе читателю даже если точку
            # снятого материала не успели удалить.
            query_filter=Filter(
                must=[
                    FieldCondition(key="locale", match=MatchValue(value=locale.value)),
                    FieldCondition(key="is_published", match=MatchValue(value=True)),
                ],
            ),
        )
        found: list[tuple[UUID, int]] = []
        for point in response.points:
            payload = point.payload or {}
            post_id = payload.get("post_id")
            if post_id is None:
                continue
            found.append((UUID(str(post_id)), int(payload.get("position", 0))))
        return found

    async def _resolve_chunks(
        self,
        found: list[tuple[UUID, int]],
        locale: Locale,
    ) -> Branch:
        """Достаёт тексты найденных чанков и сворачивает их до материалов.

        Материал попадает в порядок один раз — по лучшему своему чанку: две
        цитаты из одной статьи для читателя одна и та же статья.
        """
        if not found:
            return Branch()

        wanted = {(post_id, position) for post_id, position in found}
        rows = await self._session.scalars(
            select(PostChunk).where(
                PostChunk.post_id.in_({post_id for post_id, _ in found}),
                PostChunk.locale == locale,
            ),
        )
        by_key = {
            (row.post_id, row.position): row
            for row in rows
            if (row.post_id, row.position) in wanted
        }

        branch = Branch()
        for post_id, position in found:
            if post_id in branch.chunks:
                continue
            row = by_key.get((post_id, position))
            if row is None:
                continue
            branch.order.append(post_id)
            branch.chunks[post_id] = row
        return branch
