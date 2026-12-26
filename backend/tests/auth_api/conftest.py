"""Регистрация и вход: учётные данные и шаги регистрации через API."""

import re

from httpx import AsyncClient, Response

from tests.conftest import OUTBOX

API = "/api/v1/auth"
# Пароль подобран под правила сложности: длина, оба регистра, цифра и
# спецсимвол. Форма не даст отправить более простой, и API тоже.
PASSWORD = "Очень-Надёжный-Пароль-7"
NEW_PASSWORD = "Ещё-Более-Надёжный-9"
CREDENTIALS = {
    "email": "reader@example.com",
    "password": PASSWORD,
    "display_name": "Читатель",
    "accepted_terms": True,
}


CODE_PATTERN = re.compile(r"\b(\d{6})\b")


async def sign_up(client: AsyncClient, **overrides: object) -> None:
    """Отправляет форму регистрации: аккаунт заведён, но почта не подтверждена."""
    response = await client.post(f"{API}/register", json={**CREDENTIALS, **overrides})
    assert response.status_code == 202, response.text
    assert response.json() == {"status": "verify_email"}


async def confirm(client: AsyncClient, email: str) -> Response:
    """Подтверждает адрес кодом из последнего письма."""
    found = CODE_PATTERN.search(OUTBOX[-1]["text"])
    assert found is not None, OUTBOX[-1]["text"]
    return await client.post(f"{API}/code", json={"email": email, "code": found.group(1)})


async def register(client: AsyncClient, **overrides: object) -> dict[str, object]:
    """Проходит весь путь читателя: регистрация и подтверждение почты кодом."""
    await sign_up(client, **overrides)
    email = str(overrides.get("email", CREDENTIALS["email"]))
    response = await confirm(client, email)
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body
