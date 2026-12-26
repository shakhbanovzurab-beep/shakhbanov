"""Вход через сервис от кнопки до сессии: возврат, второй фактор и привязка по почте.

Провайдер подменяется на уровне обмена кода — протокол проверяет
`test_oauth_protocols`, а здесь проверяются обещания маршрутов: cookie
похода одноразовая и сверяется с `state`, второй фактор не обходится, а
совпавшая почта не отдаёт аккаунт без кода из письма, введённого в том же
браузере.
"""

import re

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import ConflictError
from app.core.security import hash_password
from app.features.auth import oauth
from app.features.auth.oauth import ExternalProfile, Grant
from app.features.auth.oauth_service import LinkRequired, OAuthService
from app.features.auth.oauth_state import PendingLink
from app.models import User, UserSettings
from tests.account_security.conftest import AUTH, enable_totp
from tests.conftest import OUTBOX, as_user

CODE = re.compile(r"\b(\d{6})\b")


@pytest.fixture(autouse=True)
def vk_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """VK ID включён одним идентификатором приложения."""
    monkeypatch.setattr(settings, "oauth_vk_client_id", "54321")


def provider_returns(monkeypatch: pytest.MonkeyPatch, profile: ExternalProfile) -> list[Grant]:
    """Подменяет обмен кода: провайдер «узнаёт» этого человека."""
    grants: list[Grant] = []

    async def exchange(_provider: object, grant: Grant) -> ExternalProfile:
        grants.append(grant)
        return profile

    monkeypatch.setattr(oauth, "exchange", exchange)
    return grants


async def go_and_return(client: AsyncClient, next_path: str = "/blog/statya") -> httpx.Response:
    """Нажимает кнопку и возвращается от провайдера с его кодом."""
    started = await client.post(f"{AUTH}/oauth/vk/start", params={"next": next_path})
    assert started.status_code == 200, started.text
    state = httpx.URL(started.json()["url"]).params["state"]
    return await client.get(
        f"{AUTH}/oauth/vk/callback",
        params={"code": "code-from-vk", "state": state, "device_id": "device-1"},
    )


def vk_profile(email: str | None, subject: str = "vk-777") -> ExternalProfile:
    """Профиль с почтой, которой провайдер не подтверждал (как у GitHub)."""
    return ExternalProfile(provider="vk", subject=subject, email=email, display_name="Иван")


def trusted_profile(email: str | None, subject: str = "vk-1") -> ExternalProfile:
    """Профиль VK ID: почту владелец решил считать подтверждённой."""
    return ExternalProfile(
        provider="vk",
        subject=subject,
        email=email,
        display_name="Иван",
        email_verified=True,
    )


def code_in_last_letter(to: str) -> str:
    """Шесть цифр из последнего письма на адрес."""
    letter = [item for item in OUTBOX if item["to"] == to][-1]
    found = CODE.search(letter["text"])
    assert found is not None
    return found.group(1)


async def test_a_new_reader_gives_consent_before_the_account_exists(
    client: AsyncClient,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Первый вход — это регистрация, и она начинается с галочек согласий."""
    grants = provider_returns(monkeypatch, trusted_profile("new@example.org"))

    returned = await go_and_return(client)

    location = httpx.URL(returned.headers["location"])
    assert (location.path, location.params["step"]) == ("/auth", "consent")
    assert location.params["next"] == "/blog/statya"
    assert "shk_access=" not in " ".join(returned.headers.get_list("set-cookie"))
    assert await session.scalar(select(User).where(User.email == "new@example.org")) is None
    # Обмену достались `code_verifier` из cookie похода и `device_id` VK ID.
    assert len(grants[0].code_verifier) >= 43
    assert grants[0].device_id == "device-1"

    refused = await client.post(f"{AUTH}/oauth/signup", json={"accepted_terms": False})
    assert refused.status_code == 422

    signed = await client.post(
        f"{AUTH}/oauth/signup",
        json={"accepted_terms": True, "marketing_consent": True},
    )

    assert signed.json() == {"status": "signed_in", "provider": "vk", "registered": True}
    assert "shk_access=" in " ".join(signed.headers.get_list("set-cookie"))
    user = await session.scalar(select(User).where(User.email == "new@example.org"))
    assert user is not None
    assert user.terms_accepted_at is not None
    assert user.marketing_consent_at is not None


async def test_consent_without_a_returned_profile_creates_nothing(client: AsyncClient) -> None:
    """Галочки без профиля, вернувшегося от сервиса, аккаунта не заводят."""
    refused = await client.post(f"{AUTH}/oauth/signup", json={"accepted_terms": True})

    assert refused.json()["error"]["code"] == "oauth_signup_missing"


async def test_a_confirmed_email_signs_into_the_existing_account_at_once(
    client: AsyncClient,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    member: User,
) -> None:
    """Почта VK ID совпала с аккаунтом — вход сразу, без кода из письма."""
    provider_returns(monkeypatch, trusted_profile(member.email))

    returned = await go_and_return(client)

    assert returned.headers["location"].endswith("/blog/statya")
    assert "shk_access=" in " ".join(returned.headers.get_list("set-cookie"))
    assert [row.provider for row in await OAuthService(session).linked(member.id)] == ["vk"]
    assert OUTBOX == []


async def test_the_flow_cookie_works_once(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Повтор того же возврата — уже без cookie похода — не входит."""
    provider_returns(monkeypatch, vk_profile(None))
    started = await client.post(f"{AUTH}/oauth/vk/start")
    state = httpx.URL(started.json()["url"]).params["state"]
    params = {"code": "c", "state": state, "device_id": "d"}

    await client.get(f"{AUTH}/oauth/vk/callback", params=params)
    replayed = await client.get(f"{AUTH}/oauth/vk/callback", params=params)

    assert "error=oauth_state_missing" in replayed.headers["location"]


async def test_a_foreign_state_is_refused(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Код, принесённый с чужой меткой, не обменивается вовсе."""
    grants = provider_returns(monkeypatch, vk_profile(None))
    await client.post(f"{AUTH}/oauth/vk/start")

    returned = await client.get(
        f"{AUTH}/oauth/vk/callback",
        params={"code": "c", "state": "x" * 43, "device_id": "d"},
    )

    assert "error=oauth_state_mismatch" in returned.headers["location"]
    assert grants == []


async def test_provider_errors_reach_the_form_as_our_codes(client: AsyncClient) -> None:
    """Текст ошибки провайдера наружу не попадает — только наш код."""
    returned = await client.get(
        f"{AUTH}/oauth/vk/callback",
        params={"error": "server_error", "error_description": "<script>"},
    )

    assert returned.headers["location"].endswith("/auth?error=oauth_provider_error")


async def test_second_factor_is_asked_after_the_provider(
    client: AsyncClient,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    member: User,
) -> None:
    """Возврат от провайдера открывает форму на шаге кода, а не тупик."""
    await enable_totp(session, member)
    await OAuthService(session).link(member, vk_profile(member.email))
    provider_returns(monkeypatch, vk_profile(member.email))

    returned = await go_and_return(client)

    location = httpx.URL(returned.headers["location"])
    assert location.path == "/auth"
    assert location.params["step"] == "mfa"
    assert location.params["next"] == "/blog/statya"
    cookies = " ".join(returned.headers.get_list("set-cookie"))
    assert "shk_mfa=" in cookies
    assert "shk_access=" not in cookies


async def test_matching_email_links_only_after_the_code_from_the_letter(
    client: AsyncClient,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    member: User,
) -> None:
    """Совпавшая почта предлагает привязку, а подтверждает её код из письма."""
    provider_returns(monkeypatch, vk_profile(member.email.upper()))

    returned = await go_and_return(client)

    location = httpx.URL(returned.headers["location"])
    assert (location.params["step"], location.params["provider"]) == ("link", "vk")
    assert "shk_access=" not in " ".join(returned.headers.get_list("set-cookie"))
    assert await OAuthService(session).linked(member.id) == []

    code = code_in_last_letter(member.email)
    wrong = "111111" if code != "111111" else "222222"
    refused = await client.post(f"{AUTH}/oauth/link/confirm", json={"code": wrong})
    assert refused.json()["error"]["code"] == "code_invalid"

    confirmed = await client.post(f"{AUTH}/oauth/link/confirm", json={"code": code})

    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["registered"] is False
    linked = await OAuthService(session).linked(member.id)
    assert [(row.provider, row.subject) for row in linked] == [("vk", "vk-777")]


async def test_the_code_works_only_in_the_browser_that_started(client: AsyncClient) -> None:
    """Без cookie ожидания код из письма ничего не привязывает."""
    refused = await client.post(f"{AUTH}/oauth/link/confirm", json={"code": "123456"})

    assert refused.status_code == 401
    assert refused.json()["error"]["code"] == "oauth_link_missing"


async def test_unconfirmed_vk_email_becomes_the_account_email_only_after_a_code(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Адрес, которого провайдер не подтверждал, подтверждается письмом."""
    provider_returns(monkeypatch, vk_profile("fresh@example.org"))

    returned = await go_and_return(client)

    assert httpx.URL(returned.headers["location"]).params["step"] == "consent"
    signed = await client.post(f"{AUTH}/oauth/signup", json={"accepted_terms": True})
    assert signed.json()["status"] == "link"
    confirmed = await client.post(
        f"{AUTH}/oauth/link/confirm",
        json={"code": code_in_last_letter("fresh@example.org")},
    )
    assert confirmed.json()["registered"] is True
    user = confirmed.json()["user"]
    assert user["email"] == "fresh@example.org"


async def test_linking_by_code_drops_a_password_nobody_proved(
    session: AsyncSession,
) -> None:
    """Пароль неподтверждённого аккаунта мог задать захватчик заранее."""
    planted = User(
        email="victim@example.org",
        display_name="Жертва",
        slug="victim",
        password_hash=await hash_password("Пароль-Захватчика-1"),
    )
    planted.settings = UserSettings()
    session.add(planted)
    await session.commit()
    service = OAuthService(session)

    with pytest.raises(LinkRequired) as offered:
        await service.sign_in(vk_profile("victim@example.org"))
    await service.offer_link(offered.value.user, "vk")
    code = code_in_last_letter("victim@example.org")
    user, registered = await service.confirm_link(
        PendingLink(user_id=planted.id, provider="vk", subject="vk-777", email=None),
        code,
    )

    assert registered is True
    assert user.password_hash is None
    assert user.email_verified_at is not None


async def test_second_factor_accounts_are_not_offered_a_link_by_email(
    session: AsyncSession,
    member: User,
) -> None:
    """Код из письма второй фактор не заменяет."""
    await enable_totp(session, member)

    with pytest.raises(ConflictError, match="уже занят"):
        await OAuthService(session).sign_in(vk_profile(member.email))


async def test_linking_goes_to_whoever_started_it(
    client: AsyncClient,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    member: User,
    author: User,
) -> None:
    """Сменившийся за время похода вошедший чужой профиль не получает."""
    provider_returns(monkeypatch, vk_profile(None))
    started = await client.post(f"{AUTH}/oauth/vk/start", headers=as_user(member))
    state = httpx.URL(started.json()["url"]).params["state"]

    returned = await client.get(
        f"{AUTH}/oauth/vk/callback",
        params={"code": "c", "state": state, "device_id": "d"},
        headers=as_user(author),
    )

    assert "error=oauth_no_session" in returned.headers["location"]
    assert await OAuthService(session).linked(author.id) == []
