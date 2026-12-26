"""Вход по коду из письма."""

import re
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.auth import service as auth_service
from app.features.auth.codes import MAX_CODE_ATTEMPTS
from app.features.auth.service import registration as auth_registration
from app.features.auth.service import signin as auth_signin
from app.models import LoginCode, User

API = "/api/v1/auth"
CREDENTIALS = {
    "email": "reader@example.com",
    "password": "Очень-Надёжный-Пароль-7",
    "display_name": "Читатель",
    "accepted_terms": True,
}
CODE_PATTERN = re.compile(r"\b(\d{6})\b")


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Перехватывает отправку писем: тесты не ходят в SMTP."""
    letters: list[dict[str, Any]] = []

    async def _deliver(*, to: str, subject: str, text: str, html: str) -> None:
        letters.append({"to": to, "subject": subject, "text": text, "html": html})

    # Письма входа уходят из трёх модулей сервиса: регистрации, входа и смены
    # пароля, — и каждый связывает `deliver` своим именем.
    for module in (auth_registration, auth_service, auth_signin):
        monkeypatch.setattr(module, "deliver", _deliver)
    return letters


def code_from(letter: dict[str, Any]) -> str:
    """Достаёт шесть цифр кода из текстовой части письма."""
    found = CODE_PATTERN.search(letter["text"])
    assert found is not None, letter["text"]
    return found.group(1)


async def test_welcome_letter_carries_only_a_code(
    client: AsyncClient,
    outbox: list[dict[str, Any]],
) -> None:
    await client.post(f"{API}/register", json=CREDENTIALS)

    letter = outbox[0]
    # Регистрация подтверждается только кодом: ссылки в письме нет, иначе у
    # читателя две дороги, а у нас вдвое больше поводов для поломки.
    assert "http" not in letter["text"]
    assert len(code_from(letter)) == 6


async def test_code_from_letter_logs_user_in(
    client: AsyncClient,
    outbox: list[dict[str, Any]],
) -> None:
    await client.post(f"{API}/register", json=CREDENTIALS)
    code = code_from(outbox[0])

    response = await client.post(
        f"{API}/code",
        json={"email": CREDENTIALS["email"], "code": code},
    )

    assert response.status_code == 200
    assert response.json()["user"]["email"] == CREDENTIALS["email"]


async def test_code_confirms_the_address(
    client: AsyncClient,
    session: AsyncSession,
    outbox: list[dict[str, Any]],
) -> None:
    await client.post(f"{API}/register", json=CREDENTIALS)

    await client.post(
        f"{API}/code",
        json={"email": CREDENTIALS["email"], "code": code_from(outbox[0])},
    )

    user = await session.scalar(select(User).where(User.email == CREDENTIALS["email"]))
    assert user is not None
    assert user.email_verified_at is not None


async def test_code_works_only_once(
    client: AsyncClient,
    outbox: list[dict[str, Any]],
) -> None:
    await client.post(f"{API}/register", json=CREDENTIALS)
    code = code_from(outbox[0])
    payload = {"email": CREDENTIALS["email"], "code": code}

    assert (await client.post(f"{API}/code", json=payload)).status_code == 200
    replay = await client.post(f"{API}/code", json=payload)

    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "code_invalid"


async def test_wrong_code_is_rejected(
    client: AsyncClient,
    outbox: list[dict[str, Any]],
) -> None:
    await client.post(f"{API}/register", json=CREDENTIALS)
    wrong = "000000" if code_from(outbox[0]) != "000000" else "111111"

    response = await client.post(
        f"{API}/code",
        json={"email": CREDENTIALS["email"], "code": wrong},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "code_invalid"


async def test_code_hides_whether_account_exists(
    client: AsyncClient,
    outbox: list[dict[str, Any]],
) -> None:
    await client.post(f"{API}/register", json=CREDENTIALS)

    unknown = await client.post(
        f"{API}/code",
        json={"email": "nobody@example.com", "code": "123456"},
    )
    wrong = await client.post(
        f"{API}/code",
        json={"email": CREDENTIALS["email"], "code": "000000"},
    )

    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()


async def test_bruteforce_burns_the_code(
    client: AsyncClient,
    outbox: list[dict[str, Any]],
) -> None:
    await client.post(f"{API}/register", json=CREDENTIALS)
    code = code_from(outbox[0])
    wrong = "000000" if code != "000000" else "111111"

    for _ in range(MAX_CODE_ATTEMPTS):
        await client.post(f"{API}/code", json={"email": CREDENTIALS["email"], "code": wrong})

    # Попытки исчерпаны: даже верный код больше не принимается.
    response = await client.post(
        f"{API}/code",
        json={"email": CREDENTIALS["email"], "code": code},
    )

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "code_attempts"


async def test_new_letter_invalidates_previous_code(
    client: AsyncClient,
    session: AsyncSession,
    outbox: list[dict[str, Any]],
) -> None:
    await client.post(f"{API}/register", json=CREDENTIALS)
    first = code_from(outbox[0])

    await client.post(f"{API}/login-code", json={"email": CREDENTIALS["email"]})
    second = code_from(outbox[1])
    assert first != second

    stale = await client.post(
        f"{API}/code",
        json={"email": CREDENTIALS["email"], "code": first},
    )
    fresh = await client.post(
        f"{API}/code",
        json={"email": CREDENTIALS["email"], "code": second},
    )

    assert stale.status_code == 401
    assert fresh.status_code == 200
    # Ровно один код остаётся в базе неиспользованным — ни одного.
    codes = (await session.scalars(select(LoginCode))).all()
    assert all(item.used_at is not None for item in codes)


async def test_code_is_never_stored_in_plain_text(
    client: AsyncClient,
    session: AsyncSession,
    outbox: list[dict[str, Any]],
) -> None:
    await client.post(f"{API}/register", json=CREDENTIALS)
    code = code_from(outbox[0])

    stored = await session.scalar(select(LoginCode))
    assert stored is not None
    assert code not in stored.code_hash
