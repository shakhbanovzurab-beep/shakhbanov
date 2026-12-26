"""Вектор поискового запроса: эмбеддинг с кэшем в Redis и отказом без падения."""

import hashlib
import json

from app.core.config import settings
from app.core.logging import get_logger
from app.features.leo.embeddings import EmbeddingClient

log = get_logger(__name__)


class QueryVectors:
    """Считает вектор запроса и держит его в кэше."""

    _embeddings: EmbeddingClient
    _redis: object

    async def _embed_query(self, query: str, degraded: list[str]) -> list[float] | None:
        """Вектор запроса; None означает, что семантики в этот раз не будет."""
        cached = await self._cached_vector(query)
        if cached is not None:
            return cached
        try:
            vectors = await self._embeddings.embed([query], settings.leo_embedding_model)
        except Exception as exc:  # noqa: BLE001 — провайдер волен упасть как угодно
            degraded.append("embedding")
            log.warning("search_embedding_degraded", error=str(exc))
            return None
        if not vectors or not vectors[0]:
            degraded.append("embedding")
            log.warning("search_embedding_empty")
            return None
        await self._store_vector(query, vectors[0])
        return vectors[0]

    def _cache_key(self, query: str) -> str:
        """Ключ кэша эмбеддинга запроса: модель входит в него намеренно."""
        digest = hashlib.sha256(query.encode()).hexdigest()[:32]
        return f"search:qemb:{settings.leo_embedding_model}:{digest}"

    async def _cached_vector(self, query: str) -> list[float] | None:
        """Ранее посчитанный вектор запроса, если он ещё живёт в Redis."""
        try:
            raw = await self._redis.get(self._cache_key(query))  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001 — кэш не обязателен для ответа
            log.warning("search_cache_read_failed", error=str(exc))
            return None
        if not raw:
            return None
        try:
            return [float(value) for value in json.loads(raw)]
        except (json.JSONDecodeError, TypeError, ValueError):
            return None

    async def _store_vector(self, query: str, vector: list[float]) -> None:
        """Кладёт вектор запроса в кэш; неудача молча игнорируется."""
        try:
            await self._redis.set(  # type: ignore[attr-defined]
                self._cache_key(query),
                json.dumps(vector),
                ex=settings.search_query_cache_ttl_seconds,
            )
        except Exception as exc:  # noqa: BLE001 — кэш не обязателен для ответа
            log.warning("search_cache_write_failed", error=str(exc))
