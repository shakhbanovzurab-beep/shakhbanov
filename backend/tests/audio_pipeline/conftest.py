"""Сборка озвучки: хранилище в памяти вместо S3."""

import pytest

from app.features.audio import service as audio_service


@pytest.fixture
def storage(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    """Хранилище в памяти вместо S3."""
    shelf: dict[str, bytes] = {}

    async def put(key: str, data: bytes, content_type: str) -> None:
        del content_type
        shelf[key] = data

    async def get(key: str) -> bytes | None:
        return shelf.get(key)

    monkeypatch.setattr(audio_service, "put_artifact", put)
    monkeypatch.setattr(audio_service, "get_artifact", get)
    return shelf
