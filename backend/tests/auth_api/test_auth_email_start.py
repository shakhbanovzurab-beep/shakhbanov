"""Единый вход по почте: один шаг и для входа, и для регистрации."""

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from tests.auth_api.conftest import API, confirm, register
from tests.conftest import OUTBOX

EMAIL = "new-reader@example.com"
START = {"email": EMAIL, "accepted_terms": True}


async def test_new_address_registers_without_a_password(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Новый адрес получает аккаунт без пароля и письмо с кодом подтверждения."""
    response = await client.post(f"{API}/email", json=START)

    assert response.status_code == 202
    assert response.json() == {"status": "sent"}
    user = await session.scalar(select(User).where(User.email == EMAIL))
    assert user is not None
    assert user.password_hash is None
    assert user.email_verified_at is None
    assert user.terms_accepted_at is not None
    # Имя не выводится из адреса: оно видно под комментариями.
    assert "new-reader" not in user.display_name
    assert OUTBOX[-1]["to"] == EMAIL


async def test_code_completes_registration_once(client: AsyncClient) -> None:
    """Первый код завершает регистрацию, следующий — обычный вход."""
    await client.post(f"{API}/email", json=START)
    first = await confirm(client, EMAIL)
    await client.post(f"{API}/email", json=START)
    second = await confirm(client, EMAIL)

    assert first.status_code == 200, first.text
    assert first.json()["registered"] is True
    assert second.status_code == 200, second.text
    assert second.json()["registered"] is False


async def test_answer_does_not_reveal_whether_account_exists(client: AsyncClient) -> None:
    """Знакомый и новый адрес получают один и тот же ответ."""
    await register(client)

    known = await client.post(
        f"{API}/email", json={"email": "reader@example.com", "accepted_terms": True}
    )
    unknown = await client.post(f"{API}/email", json=START)

    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()


async def test_known_address_gets_a_login_code_and_keeps_its_account(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Вернувшийся читатель входит по коду; второй аккаунт не заводится."""
    await register(client)
    OUTBOX.clear()

    await client.post(f"{API}/email", json={"email": "reader@example.com", "accepted_terms": True})
    response = await confirm(client, "reader@example.com")

    assert response.status_code == 200, response.text
    assert response.json()["registered"] is False
    users = (await session.scalars(select(User).where(User.email == "reader@example.com"))).all()
    assert len(users) == 1


async def test_consent_is_mandatory(client: AsyncClient) -> None:
    """Без согласия на обработку данных ни вход, ни регистрация не начинаются."""
    response = await client.post(f"{API}/email", json={"email": EMAIL, "accepted_terms": False})

    assert response.status_code == 422
    assert OUTBOX == []
