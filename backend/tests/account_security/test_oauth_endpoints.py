"""Вход через сторонние сервисы: эндпоинты и обмен с провайдером."""

from typing import Any

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import settings
from app.features.auth import oauth, oauth_providers
from tests.account_security.conftest import AUTH


async def test_oauth_endpoints_answer_only_for_configured_providers(
    client: AsyncClient,
) -> None:
    """Ненастроенный провайдер отвечает отказом, а не пустой страницей."""
    listed = await client.get(f"{AUTH}/oauth")
    started = await client.post(f"{AUTH}/oauth/google/start")
    returned = await client.get(f"{AUTH}/oauth/google/callback", params={"code": "x", "state": "y"})

    assert listed.json() == []
    assert started.status_code == 404
    assert started.json()["error"]["code"] == "oauth_provider_unknown"
    assert returned.status_code == 303
    assert "error=oauth_provider_unknown" in returned.headers["location"]


async def test_callback_without_state_sends_the_reader_back(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Код авторизации без своей метки не принимается.

    Без сверки любой сайт может подсунуть читателю свой код и привязать его
    аккаунт у нас к своему аккаунту у провайдера.

    Отказ здесь — переход, а не JSON: сюда приходит человек в браузере, и
    страница ошибки API вместо формы входа была бы тупиком.
    """
    monkeypatch.setattr(settings, "oauth_google_client_id", "client-123")
    monkeypatch.setattr(settings, "oauth_google_client_secret", settings.secret_key)

    response = await client.get(
        f"{AUTH}/oauth/google/callback",
        params={"code": "code-from-provider", "state": "не наша метка"},
    )

    assert response.status_code == 303
    assert "error=oauth_state_missing" in response.headers["location"]


async def test_callback_declined_by_the_reader_is_not_an_error_page(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Читатель нажал «отмена» у провайдера — это обычный исход."""
    monkeypatch.setattr(settings, "oauth_google_client_id", "client-123")
    monkeypatch.setattr(settings, "oauth_google_client_secret", settings.secret_key)

    response = await client.get(f"{AUTH}/oauth/google/callback", params={"error": "access_denied"})

    assert response.status_code == 303
    assert "/auth?error=oauth_cancelled" in response.headers["location"]


async def test_exchange_reads_the_profile_from_the_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Профиль читается запросом к провайдеру, а не разбором подписи.

    Разбор `id_token` потребовал бы загрузки и кэширования ключей провайдера;
    запрос сервер-серверу по TLS подделает только тот, кто уже подделал TLS до
    самого провайдера.
    """
    monkeypatch.setattr(settings, "oauth_google_client_id", "client-123")
    monkeypatch.setattr(settings, "oauth_google_client_secret", settings.secret_key)
    provider = oauth_providers.require("google")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "provider-token"})
        assert request.headers["authorization"] == "Bearer provider-token"
        return httpx.Response(
            200,
            json={
                "sub": "12345",
                "email": "Person@Example.org",
                "email_verified": True,
                "name": "Человек",
            },
        )

    transport = httpx.MockTransport(handler)
    original = httpx.AsyncClient

    def patched(**kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = transport
        return original(**kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", patched)
    profile = await oauth.exchange(
        provider,
        oauth.Grant(code="code-from-provider", state="s", code_verifier="v" * 43),
    )

    assert profile.subject == "12345"
    # Почта нормализуется здесь же: сравнение адресов идёт без учёта регистра.
    assert profile.email == "person@example.org"
    assert profile.display_name == "Человек"
    assert profile.email_verified
