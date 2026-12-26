"""Регистрация: подтверждение почты, адреса, согласия."""

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from tests.auth_api.conftest import API, CREDENTIALS, PASSWORD, confirm, register, sign_up
from tests.conftest import OUTBOX


async def test_confirmed_registration_returns_tokens_and_profile(client: AsyncClient) -> None:
    body = await register(client)

    assert body["token_type"] == "bearer"
    assert body["access_token"] != body["refresh_token"]
    user = body["user"]
    assert isinstance(user, dict)
    assert user["email"] == "reader@example.com"
    assert user["role"] == "reader"
    assert user["slug"] == "chitatel"


async def test_confirmation_sets_httponly_cookies(client: AsyncClient) -> None:
    await sign_up(client)

    response = await confirm(client, str(CREDENTIALS["email"]))

    cookies = response.headers.get_list("set-cookie")
    assert any("shk_access=" in c and "HttpOnly" in c for c in cookies)
    assert any("shk_refresh=" in c and "HttpOnly" in c for c in cookies)


async def test_register_alone_issues_no_session(client: AsyncClient) -> None:
    """Пока почта не подтверждена, регистрации нет: ни токенов, ни cookie."""
    response = await client.post(f"{API}/register", json=CREDENTIALS)

    assert response.status_code == 202
    assert response.json() == {"status": "verify_email"}
    assert response.headers.get_list("set-cookie") == []


async def test_login_before_confirmation_is_refused(client: AsyncClient) -> None:
    await sign_up(client)

    response = await client.post(
        f"{API}/login",
        json={"email": CREDENTIALS["email"], "password": PASSWORD},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "email_unverified"
    # Читателю есть куда идти за кодом: письмо ушло повторно.
    assert len(OUTBOX) == 2


async def test_login_works_after_confirmation(client: AsyncClient) -> None:
    await register(client)

    response = await client.post(
        f"{API}/login",
        json={"email": CREDENTIALS["email"], "password": PASSWORD},
    )

    assert response.status_code == 200


async def test_unconfirmed_email_can_be_registered_again(client: AsyncClient) -> None:
    """Неподтверждённый аккаунт не занимает адрес: письмо могло не дойти."""
    await sign_up(client)

    await sign_up(client, display_name="Читатель-2")

    body = await register(client, display_name="Читатель-2")
    user = body["user"]
    assert isinstance(user, dict)
    assert user["display_name"] == "Читатель-2"


async def test_register_never_returns_password_hash(client: AsyncClient) -> None:
    """Наружу уходит факт, а не пароль.

    Проверка была на подстроку «password» целиком, и запрещала в том числе
    честный флаг `has_password` — по нему кабинет решает, спрашивать ли пароль
    при удалении аккаунта. Запрещено ровно то, что и должно быть запрещено:
    сам пароль, его хеш и алгоритм, которым он посчитан.
    """
    body = await register(client)
    payload = str(body["user"])

    assert "password_hash" not in payload
    assert PASSWORD not in payload
    assert "argon2" not in payload


async def test_register_hides_whether_the_address_is_taken(client: AsyncClient) -> None:
    """Ответ на занятый адрес неотличим от ответа на свободный.

    Прежде занятый адрес получал отдельный код `email_taken`, и форма
    регистрации работала перечислителем зарегистрированных адресов. Владельцу
    занятого адреса уходит письмо о попытке: он узнаёт о ней от нас, а не от
    того, кто её предпринял.
    """
    await register(client)
    OUTBOX.clear()

    response = await client.post(f"{API}/register", json=CREDENTIALS)

    assert response.status_code == 202
    assert response.json() == {"status": "verify_email"}
    assert [letter["to"] for letter in OUTBOX] == [CREDENTIALS["email"]]


async def test_register_assigns_unique_slugs(client: AsyncClient) -> None:
    first = await register(client)
    second = await register(client, email="another@example.com")

    first_user, second_user = first["user"], second["user"]
    assert isinstance(first_user, dict)
    assert isinstance(second_user, dict)
    assert first_user["slug"] != second_user["slug"]


async def test_register_requires_consent_checkbox(client: AsyncClient) -> None:
    response = await client.post(f"{API}/register", json={**CREDENTIALS, "accepted_terms": False})

    assert response.status_code == 422


async def test_register_records_when_consent_was_given(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    await register(client)

    user = await session.scalar(select(User).where(User.email == CREDENTIALS["email"]))
    assert user is not None
    assert user.terms_accepted_at is not None
    # Второй чекбокс не отмечен: рассылки не ждём.
    assert user.marketing_consent_at is None
    assert user.settings is not None
    assert user.settings.email_digest is False


async def test_marketing_consent_turns_on_the_digest(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    await register(client, marketing_consent=True)

    user = await session.scalar(select(User).where(User.email == CREDENTIALS["email"]))
    assert user is not None
    assert user.marketing_consent_at is not None
    assert user.settings is not None
    assert user.settings.email_digest is True
