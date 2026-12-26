"""Клиент Qdrant: векторное хранилище статей и профилей пользователей."""

from typing import Final

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, VectorParams

from app.core.config import settings

POSTS_COLLECTION: Final = "posts"
POST_CHUNKS_COLLECTION: Final = "post_chunks"
USER_PROFILES_COLLECTION: Final = "user_profiles"
NEWS_EVENTS_COLLECTION: Final = "news_events"

_client: AsyncQdrantClient | None = None


def get_qdrant() -> AsyncQdrantClient:
    """Возвращает ленивый общий клиент Qdrant."""
    global _client  # noqa: PLW0603 — один клиент на процесс
    if _client is None:
        api_key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
        _client = AsyncQdrantClient(url=settings.qdrant_url, api_key=api_key)
    return _client


async def ensure_collections(dim: int | None = None) -> None:
    """Идемпотентно создаёт коллекции RecSys: статьи и профили пользователей.

    Чанки сюда не входят. В `posts` и `user_profiles` лежат поведенческие
    векторы двухбашенной модели, у смысловых эмбеддингов размерность своя, и
    общий параметр размера был бы ошибкой, как только появится вторая модель.
    """
    size = dim or settings.recsys_embedding_dim
    await _ensure(POSTS_COLLECTION, size)
    await _ensure(USER_PROFILES_COLLECTION, size)


async def ensure_chunk_collection(dim: int | None = None) -> None:
    """Идемпотентно создаёт коллекцию смысловых эмбеддингов чанков."""
    await _ensure(POST_CHUNKS_COLLECTION, dim or settings.search_embedding_dim)


async def ensure_news_collection(dim: int | None = None) -> None:
    """Идемпотентно создаёт коллекцию центроидов новостных событий.

    Своя коллекция, а не общая с чанками: модель другая, размерность другая,
    и живут точки ровно столько, сколько длится окно кластеризации.
    """
    await _ensure(NEWS_EVENTS_COLLECTION, dim or settings.news_embedding_dim)


async def _ensure(name: str, size: int) -> None:
    """Создаёт коллекцию нужного размера, если её ещё нет."""
    client = get_qdrant()
    existing = {c.name for c in (await client.get_collections()).collections}
    if name not in existing:
        await client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(size=size, distance=Distance.COSINE),
        )


async def close_qdrant() -> None:
    """Закрывает клиент при остановке приложения."""
    global _client  # noqa: PLW0603 — освобождаем общий клиент
    if _client is not None:
        await _client.close()
        _client = None
