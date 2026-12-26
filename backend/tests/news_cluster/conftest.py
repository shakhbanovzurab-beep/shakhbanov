"""Сборка событий: Qdrant в памяти на каждый тест."""

from collections.abc import AsyncIterator

import pytest
from qdrant_client import AsyncQdrantClient

from app.core import vectors


@pytest.fixture
async def qdrant() -> AsyncIterator[None]:
    """Qdrant в памяти: коллекция своя на каждый тест."""
    previous = vectors._client
    vectors._client = AsyncQdrantClient(":memory:")
    try:
        yield
    finally:
        await vectors._client.close()
        vectors._client = previous
