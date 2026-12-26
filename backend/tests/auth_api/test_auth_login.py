"""Вход: пароль, регистр почты, неразличимость отказов."""

from httpx import AsyncClient

from tests.auth_api.conftest import API, CREDENTIALS, PASSWORD, register


async def test_login_succeeds_with_correct_password(client: AsyncClient) -> None:
    await register(client)

    response = await client.post(
        f"{API}/login",
        json={"email": CREDENTIALS["email"], "password": PASSWORD},
    )

    assert response.status_code == 200
    assert response.json()["access_token"]


async def test_login_is_case_insensitive_for_email(client: AsyncClient) -> None:
    await register(client)

    response = await client.post(
        f"{API}/login",
        json={"email": "READER@Example.com", "password": PASSWORD},
    )

    assert response.status_code == 200


async def test_login_rejects_wrong_password(client: AsyncClient) -> None:
    await register(client)

    response = await client.post(
        f"{API}/login",
        json={"email": CREDENTIALS["email"], "password": "Неправильный-Пароль-1"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "bad_credentials"


async def test_login_hides_whether_account_exists(client: AsyncClient) -> None:
    missing = await client.post(
        f"{API}/login",
        json={"email": "nobody@example.com", "password": PASSWORD},
    )
    await register(client)
    wrong = await client.post(
        f"{API}/login",
        json={"email": CREDENTIALS["email"], "password": "Неправильный-Пароль-1"},
    )

    assert missing.status_code == wrong.status_code == 401
    assert missing.json() == wrong.json()


async def test_login_code_response_does_not_leak_existence(client: AsyncClient) -> None:
    await register(client)

    known = await client.post(f"{API}/login-code", json={"email": CREDENTIALS["email"]})
    unknown = await client.post(f"{API}/login-code", json={"email": "nobody@example.com"})

    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()


async def test_no_link_login_endpoint_is_left_behind(client: AsyncClient) -> None:
    """Вход по ссылке снят целиком, а не только убран из письма.

    Ручка, которую нечем накормить, — это не безобидный остаток: она принимает
    подписанные токены, а гасить их больше нечему.
    """
    response = await client.post(f"{API}/magic-link/consume", json={"token": "x" * 32})

    assert response.status_code == 404
