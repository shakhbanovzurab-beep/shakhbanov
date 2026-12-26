"""Вход через VK ID и Яндекс: что уходит провайдеру и как читается ответ.

Провайдер подменяется `httpx.MockTransport`, и проверяются обещания
протокола, а не вызовы: PKCE на каждом походе, `device_id` и `state` в обмене
у VK ID, заголовок `OAuth` у Яндекса, недоверие к неподтверждённой почте и
внятный отказ вместо падения, когда сервис молчит.
"""

import base64
import hashlib
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import settings
from app.core.errors import AuthenticationError
from app.features.auth import oauth, oauth_providers
from app.features.auth.oauth_state import OAuthFlow, safe_next

Handler = Callable[[httpx.Request], httpx.Response]
GRANT = oauth.Grant(
    code="code-from-provider",
    state="s" * 43,
    code_verifier="v" * 64,
    device_id="device-1",
)


def mock_provider(monkeypatch: pytest.MonkeyPatch, handler: Handler) -> list[httpx.Request]:
    """Направляет запросы к провайдеру в обработчик и запоминает их."""
    seen: list[httpx.Request] = []

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    transport = httpx.MockTransport(recording)
    original = httpx.AsyncClient

    def patched(**kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = transport
        return original(**kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", patched)
    return seen


def form(request: httpx.Request) -> dict[str, str]:
    """Тело запроса формой."""
    return dict(httpx.QueryParams(request.content.decode()))


@pytest.fixture
def vk(monkeypatch: pytest.MonkeyPatch) -> oauth_providers.Provider:
    """VK ID с одним идентификатором приложения — без ключей."""
    monkeypatch.setattr(settings, "oauth_vk_client_id", "54321")
    return oauth_providers.require("vk")


def vk_answers(*, token: dict[str, object] | None = None) -> Handler:
    """Ответы VK ID на обмен и на запрос профиля."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth2/auth":
            return httpx.Response(
                200,
                json=token or {"access_token": "vk-token", "user_id": 777, "state": GRANT.state},
            )
        return httpx.Response(
            200,
            json={
                "user": {
                    "user_id": "777",
                    "first_name": "Иван",
                    "last_name": "Петров",
                    "email": "Ivan@Example.org",
                },
            },
        )

    return handler


def test_vk_is_enabled_by_the_application_id_alone(vk: oauth_providers.Provider) -> None:
    """VK ID обменивает код без секрета: его место занимает PKCE."""
    assert vk.title == "VK ID"
    assert [item.key for item in oauth_providers.enabled()] == ["vk"]


def test_every_flow_carries_pkce_and_a_long_state(vk: oauth_providers.Provider) -> None:
    """VK ID требует `state` от 32 знаков и PKCE с методом S256."""
    flow = OAuthFlow.begin("vk", None, "/blog/statya")
    url = httpx.URL(oauth_providers.authorize_url(vk, flow.state, flow.code_challenge()))

    digest = hashlib.sha256(flow.code_verifier.encode()).digest()
    assert url.host == "id.vk.ru"
    assert len(flow.state) >= 32
    assert 43 <= len(flow.code_verifier) <= 128
    assert url.params["code_challenge"] == base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    assert url.params["code_challenge_method"] == "S256"
    assert url.params["redirect_uri"].endswith("/api/v1/auth/oauth/vk/callback")
    assert "email" in url.params["scope"].split()
    # Отпечаток уходит провайдеру, сам `code_verifier` — нет.
    assert flow.code_verifier not in str(url)


@pytest.mark.parametrize(
    ("raw", "kept"),
    [
        ("/blog/statya?ref=1", "/blog/statya?ref=1"),
        ("/en/news/x", "/en/news/x"),
        ("//evil.example/path", None),
        ("/\\evil.example", None),
        ("https://evil.example/", None),
        ("blog", None),
        (None, None),
    ],
)
def test_return_address_is_a_path_on_this_site(raw: str | None, kept: str | None) -> None:
    """Иначе вход через сервис стал бы открытым редиректом."""
    assert safe_next(raw) == kept


async def test_vk_exchange_sends_device_and_state_and_reads_the_nested_profile(
    monkeypatch: pytest.MonkeyPatch,
    vk: oauth_providers.Provider,
) -> None:
    """Обмен у VK ID несёт `device_id`, `state` и `code_verifier`, но не секрет."""
    seen = mock_provider(monkeypatch, vk_answers())

    profile = await oauth.exchange(vk, GRANT)

    exchange, user_info = (form(request) for request in seen)
    assert exchange["code_verifier"] == GRANT.code_verifier
    assert exchange["device_id"] == "device-1"
    assert exchange["state"] == GRANT.state
    assert "client_secret" not in exchange
    assert "service_token" not in exchange
    assert user_info == {"access_token": "vk-token", "client_id": "54321"}
    assert profile.subject == "777"
    assert profile.display_name == "Иван Петров"
    assert profile.email == "ivan@example.org"
    # VK ID не говорит, подтверждён ли адрес; считать его подтверждённым —
    # решение владельца (быстрый вход без кода из письма).
    assert profile.email_verified is True


async def test_confidential_vk_application_sends_its_service_token(
    monkeypatch: pytest.MonkeyPatch,
    vk: oauth_providers.Provider,
) -> None:
    """Конфиденциальное приложение VK ID без сервисного ключа не обменяет код."""
    monkeypatch.setattr(settings, "oauth_vk_service_token", SecretStr("service-key"))
    seen = mock_provider(monkeypatch, vk_answers())

    await oauth.exchange(vk, GRANT)

    assert form(seen[0])["service_token"] == "service-key"


@pytest.mark.parametrize(
    ("grant", "token", "expected"),
    [
        (
            oauth.Grant(code="c", state=GRANT.state, code_verifier=GRANT.code_verifier),
            None,
            "oauth_no_code",
        ),
        (GRANT, {"access_token": "t", "state": "чужая метка"}, "oauth_state_mismatch"),
        (GRANT, {"access_token": "t", "user_id": 1, "state": GRANT.state}, "oauth_bad_profile"),
        (GRANT, {"error": "invalid_grant"}, "oauth_token_failed"),
    ],
)
async def test_vk_answers_that_do_not_add_up_are_refused(
    monkeypatch: pytest.MonkeyPatch,
    vk: oauth_providers.Provider,
    grant: oauth.Grant,
    token: dict[str, object] | None,
    expected: str,
) -> None:
    """Без устройства, с чужим `state` или чужим человеком входа нет."""
    mock_provider(monkeypatch, vk_answers(token=token))

    with pytest.raises(AuthenticationError) as refused:
        await oauth.exchange(vk, grant)

    assert refused.value.code == expected


async def test_yandex_profile_is_read_with_the_oauth_scheme(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Яндекс ID ждёт `Authorization: OAuth …` и отдаёт подтверждённый адрес."""
    monkeypatch.setattr(settings, "oauth_yandex_client_id", "ya-client")
    monkeypatch.setattr(settings, "oauth_yandex_client_secret", SecretStr("ya-secret"))
    provider = oauth_providers.require("yandex")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth.yandex.ru":
            return httpx.Response(200, json={"access_token": "ya-token"})
        return httpx.Response(
            200,
            json={"id": "1130000", "default_email": "reader@yandex.ru", "real_name": "Читатель"},
        )

    seen = mock_provider(monkeypatch, handler)
    profile = await oauth.exchange(provider, GRANT)

    exchange = form(seen[0])
    assert exchange["client_secret"] == "ya-secret"
    assert exchange["code_verifier"] == GRANT.code_verifier
    assert "device_id" not in exchange
    assert seen[1].headers["authorization"] == "OAuth ya-token"
    assert profile.subject == "1130000"
    assert profile.email_verified is True


async def test_a_silent_provider_is_a_refusal_not_a_crash(
    monkeypatch: pytest.MonkeyPatch,
    vk: oauth_providers.Provider,
) -> None:
    """Таймаут провайдера превращается в код отказа для формы входа."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout", request=request)

    mock_provider(monkeypatch, handler)

    with pytest.raises(AuthenticationError) as refused:
        await oauth.exchange(vk, GRANT)

    assert refused.value.code == "oauth_unavailable"
