"""Пароли: смена и правила стойкости."""

from httpx import AsyncClient

from tests.auth_api.conftest import API, CREDENTIALS, NEW_PASSWORD, PASSWORD, register


async def test_change_password_invalidates_old_password(client: AsyncClient) -> None:
    body = await register(client)
    headers = {"Authorization": f"Bearer {body['access_token']}"}

    changed = await client.post(
        f"{API}/password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=headers,
    )
    assert changed.status_code == 200
    # Взамен погашенной пары сразу выдаётся новая: смена пароля обрывает
    # чужие сессии, а не собственную вкладку читателя.
    assert changed.json()["access_token"]

    old = await client.post(
        f"{API}/login",
        json={"email": CREDENTIALS["email"], "password": PASSWORD},
    )
    new = await client.post(
        f"{API}/login",
        json={"email": CREDENTIALS["email"], "password": NEW_PASSWORD},
    )

    assert old.status_code == 401
    assert new.status_code == 200


async def test_change_password_rejects_wrong_current(client: AsyncClient) -> None:
    body = await register(client)

    response = await client.post(
        f"{API}/password",
        json={"current_password": "Совсем-Не-Тот-Пароль-1", "new_password": NEW_PASSWORD},
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "bad_password"


async def test_short_password_is_rejected(client: AsyncClient) -> None:
    response = await client.post(f"{API}/register", json={**CREDENTIALS, "password": "1234"})

    assert response.status_code == 422


async def test_register_rejects_password_without_digit(client: AsyncClient) -> None:
    payload = {**CREDENTIALS, "password": "Пароль-Без-Цифры"}
    response = await client.post(f"{API}/register", json=payload)

    assert response.status_code == 422


async def test_register_rejects_password_in_one_case(client: AsyncClient) -> None:
    payload = {**CREDENTIALS, "password": "пароль-строчный-7"}
    response = await client.post(f"{API}/register", json=payload)

    assert response.status_code == 422


async def test_register_rejects_password_without_symbol(client: AsyncClient) -> None:
    payload = {**CREDENTIALS, "password": "ПарольБезСимвола7"}
    response = await client.post(f"{API}/register", json=payload)

    assert response.status_code == 422


async def test_login_does_not_apply_new_password_rules(client: AsyncClient) -> None:
    """Правила сложности касаются новых паролей, а не входа со старым.

    Иначе аккаунты, заведённые до ужесточения требований, получили бы 422
    вместо обычного ответа о неверных данных и потеряли бы доступ.
    """
    await register(client)

    response = await client.post(
        f"{API}/login",
        json={"email": CREDENTIALS["email"], "password": "простой-пароль"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "bad_credentials"


async def test_change_password_requires_strong_new_password(client: AsyncClient) -> None:
    body = await register(client)

    response = await client.post(
        f"{API}/password",
        json={"current_password": PASSWORD, "new_password": "слабый-пароль"},
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )

    assert response.status_code == 422
