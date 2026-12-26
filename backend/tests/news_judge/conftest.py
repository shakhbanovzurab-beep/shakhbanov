"""Оценка событий: Qdrant в памяти и ключ провайдера для каждого теста."""

from collections.abc import AsyncIterator

import pytest
from pydantic import SecretStr
from qdrant_client import AsyncQdrantClient

from app.core import vectors
from app.core.config import settings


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


@pytest.fixture(autouse=True)
def _key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ключ провайдера: без него клиент отказывает до всякого запроса."""
    monkeypatch.setattr(settings, "openrouter_api_key", SecretStr("test-key"))
