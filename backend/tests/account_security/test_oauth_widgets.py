"""Фирменные кнопки: код от VK ID One Tap и токен от кнопки Яндекс ID.

Кнопки отдают результат странице, а не переходом, и проверяются те же
обещания, что у перехода: `state` сверяется с cookie похода, код
обменивается с `code_verifier` сервера, второй фактор не обходится, новый
читатель сначала даёт согласия.
"""

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.auth import oauth
from app.features.auth.oauth import ExternalProfile, Grant
from app.features.auth.oauth_providers import Provider
from app.features.auth.oauth_service import OAuthService
from app.models import User
from tests.account_security.conftest import AUTH, enable_totp


@pytest.fixture(autouse=True)
def providers_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """VK ID и Яндекс ID включены."""
    monkeypatch.setattr(settings, "oauth_vk_client_id", "54321")
    monkeypatch.setattr(settings, "oauth_yandex_client_id", "ya-client")
    monkeypatch.setattr(settings, "oauth_yandex_client_secret", settings.secret_key)


def vk_returns(monkeypatch: pytest.MonkeyPatch, profile: ExternalProfile) -> list[Grant]:
    """Подменяет обмен кода VK ID."""
    grants: list[Grant] = []

    async def exchange(_provider: Provider, grant: Grant) -> ExternalProfile:
        grants.append(grant)
        return profile

    monkeypatch.setattr(oauth, "exchange", exchange)
    return grants


def profile_of(provider: str, email: str) -> ExternalProfile:
    """Профиль с подтверждённой провайдером почтой."""
    return ExternalProfile(
        provider=provider,
        subject=f"{provider}-1",
        email=email,
        display_name="Иван",
        email_verified=True,
    )


async def one_tap_state(client: AsyncClient) -> str:
    """`state`, который One Tap получает при открытии формы."""
    started = await client.post(f"{AUTH}/oauth/vk/start", params={"next": "/blog/x"})
    body = started.json()
    assert body["redirect_uri"].endswith("/api/v1/auth/oauth/vk/callback")
    assert len(body["code_challenge"]) == 43
    return str(body["state"])


async def test_one_tap_code_signs_in_with_the_server_verifier(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    member: User,
) -> None:
    """Код от One Tap обменивает сервер — с `code_verifier` из cookie похода."""
    grants = vk_returns(monkeypatch, profile_of("vk", member.email))
    state = await one_tap_state(client)

    answered = await client.post(
        f"{AUTH}/oauth/vk/code",
        json={"code": "c", "state": state, "device_id": "d"},
    )

    assert answered.json() == {"status": "signed_in", "provider": "vk", "registered": False}
    assert "shk_access=" in " ".join(answered.headers.get_list("set-cookie"))
    assert grants[0].device_id == "d"
    assert len(grants[0].code_verifier) >= 43


async def test_one_tap_code_with_a_foreign_state_is_refused(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Подсунутый код с чужой меткой не обменивается."""
    grants = vk_returns(monkeypatch, profile_of("vk", "x@example.org"))
    await one_tap_state(client)

    answered = await client.post(
        f"{AUTH}/oauth/vk/code",
        json={"code": "c", "state": "x" * 43, "device_id": "d"},
    )

    assert answered.json()["error"]["code"] == "oauth_state_mismatch"
    assert grants == []


async def test_one_tap_asks_for_the_second_factor(
    client: AsyncClient,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    member: User,
) -> None:
    """Второй фактор — тот же отказ с challenge в cookie, что у входа по коду."""
    await enable_totp(session, member)
    vk_returns(monkeypatch, profile_of("vk", member.email))
    state = await one_tap_state(client)

    answered = await client.post(
        f"{AUTH}/oauth/vk/code",
        json={"code": "c", "state": state, "device_id": "d"},
    )

    assert answered.status_code == 401
    assert answered.json()["error"]["code"] == "mfa_required"
    assert "shk_mfa=" in answered.headers["set-cookie"]


async def test_yandex_token_of_a_new_reader_leads_to_consent(
    client: AsyncClient,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Токен кнопки Яндекса: новый читатель — шаг согласий, затем аккаунт."""

    async def from_token(_provider: Provider, token: str) -> ExternalProfile:
        assert token == "ya-token"
        return profile_of("yandex", "reader@yandex.ru")

    monkeypatch.setattr(oauth, "profile_from_token", from_token)

    answered = await client.post(f"{AUTH}/oauth/yandex/token", json={"access_token": "ya-token"})
    assert answered.json() == {"status": "consent", "provider": "yandex", "registered": False}

    signed = await client.post(f"{AUTH}/oauth/signup", json={"accepted_terms": True})

    assert signed.json()["registered"] is True
    user = await OAuthService(session).sign_in(profile_of("yandex", "reader@yandex.ru"))
    assert user.email == "reader@yandex.ru"
    assert user.marketing_consent_at is None


async def test_token_entry_exists_only_where_the_provider_vouches_for_tokens(
    client: AsyncClient,
) -> None:
    """VK ID не подтверждает владельца токена — входа по токену у него нет."""
    answered = await client.post(f"{AUTH}/oauth/vk/token", json={"access_token": "t"})

    assert answered.status_code == 404


async def test_a_token_issued_to_another_application_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Токен чужого приложения не открывает вход от имени его владельца."""
    from app.features.auth import oauth_providers  # noqa: PLC0415

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "OAuth stolen"
        return httpx.Response(200, json={"id": "1", "client_id": "someone-else"})

    original = httpx.AsyncClient

    def patched(**kwargs: object) -> httpx.AsyncClient:
        return original(transport=httpx.MockTransport(handler), timeout=5.0)

    monkeypatch.setattr(httpx, "AsyncClient", patched)

    with pytest.raises(Exception, match="неожиданным") as refused:
        await oauth.profile_from_token(oauth_providers.require("yandex"), "stolen")

    assert getattr(refused.value, "code", None) == "oauth_bad_profile"
