"""Сессии: ротация токенов, выход с одного и со всех устройств."""

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RefreshToken
from tests.auth_api.conftest import API, CREDENTIALS, PASSWORD, register


async def test_refresh_rotates_and_revokes_previous_token(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    body = await register(client)
    old_refresh = body["refresh_token"]
    assert isinstance(old_refresh, str)

    rotated = await client.post(f"{API}/refresh", json={"refresh_token": old_refresh})
    assert rotated.status_code == 200
    assert rotated.json()["refresh_token"] != old_refresh

    replay = await client.post(f"{API}/refresh", json={"refresh_token": old_refresh})
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "refresh_reused"

    # Повторное предъявление отозванного токена гасит все сессии сразу.
    # Законный клиент после ротации хранит только новый; старый остаётся лишь
    # у того, кто снял копию. Иначе выигрывает тот, кто обновится первым, а
    # владелец аккаунта видит обычный выход по истечении срока.
    stored = (await session.scalars(select(RefreshToken))).all()
    assert sum(1 for token in stored if token.revoked_at is None) == 0


async def test_reuse_of_a_rotated_token_kills_every_session(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Кража refresh-токена не оставляет нападающего внутри аккаунта."""
    body = await register(client)
    stolen = body["refresh_token"]
    assert isinstance(stolen, str)

    legitimate = await client.post(f"{API}/refresh", json={"refresh_token": stolen})
    fresh = legitimate.json()["refresh_token"]

    await client.post(f"{API}/refresh", json={"refresh_token": stolen})

    after_reuse = await client.post(f"{API}/refresh", json={"refresh_token": fresh})
    assert after_reuse.status_code == 401


async def test_access_token_is_not_accepted_as_refresh(client: AsyncClient) -> None:
    body = await register(client)

    response = await client.post(f"{API}/refresh", json={"refresh_token": body["access_token"]})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "token_wrong_type"


async def test_logout_revokes_only_that_session(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    first = await register(client)
    second = await client.post(
        f"{API}/login",
        json={"email": CREDENTIALS["email"], "password": PASSWORD},
    )

    response = await client.post(f"{API}/logout", json={"refresh_token": first["refresh_token"]})
    assert response.status_code == 204

    still_valid = await client.post(
        f"{API}/refresh",
        json={"refresh_token": second.json()["refresh_token"]},
    )
    assert still_valid.status_code == 200

    # Выход отозвал только первую сессию; вторая пережила его и ротировалась.
    stored = (await session.scalars(select(RefreshToken))).all()
    assert sum(1 for token in stored if token.revoked_at is None) == 1


async def test_logout_everywhere_requires_auth(client: AsyncClient) -> None:
    assert (await client.post(f"{API}/logout-everywhere", json={})).status_code == 401


async def test_logout_everywhere_revokes_all_sessions(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    body = await register(client)
    await client.post(
        f"{API}/login",
        json={"email": CREDENTIALS["email"], "password": PASSWORD},
    )

    response = await client.post(
        f"{API}/logout-everywhere",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )

    assert response.status_code == 204
    stored = (await session.scalars(select(RefreshToken))).all()
    assert all(token.revoked_at is not None for token in stored)
