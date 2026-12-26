"""Кабинет: смена почты — только с подтверждением кодом."""

import re

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from tests.cabinet.conftest import ME
from tests.conftest import OUTBOX, as_user

CODE_PATTERN = re.compile(r"\b(\d{6})\b")


async def confirm_code_for(client: AsyncClient, user: User, purpose: str) -> str:
    """Запрашивает код подтверждения действия и достаёт его из письма."""
    OUTBOX.clear()
    response = await client.post(
        f"{ME}/confirm-code",
        headers=as_user(user),
        json={"purpose": purpose},
    )
    assert response.status_code == 202, response.text
    found = CODE_PATTERN.search(OUTBOX[-1]["text"])
    assert found is not None
    return found.group(1)


async def test_email_change_sends_code_to_the_new_address(
    client: AsyncClient,
    session: AsyncSession,
    reader: User,
) -> None:
    """Код уходит на новый адрес, предупреждение — на прежний."""
    code = await confirm_code_for(client, reader, "change_email")
    OUTBOX.clear()

    response = await client.post(
        f"{ME}/email",
        headers=as_user(reader),
        json={"new_email": "new@shakhbanov.org", "code": code},
    )

    assert response.status_code == 202
    assert response.json()["new_email"] == "new@shakhbanov.org"
    recipients = {letter["to"] for letter in OUTBOX}
    assert recipients == {"new@shakhbanov.org", "reader@shakhbanov.org"}

    sent_code = CODE_PATTERN.search(
        next(letter["text"] for letter in OUTBOX if letter["to"] == "new@shakhbanov.org"),
    )
    assert sent_code is not None

    confirmed = await client.post(
        f"{ME}/email/confirm",
        headers=as_user(reader),
        json={"code": sent_code.group(1)},
    )

    assert confirmed.status_code == 200
    assert confirmed.json()["email"] == "new@shakhbanov.org"
    await session.refresh(reader)
    assert reader.email == "new@shakhbanov.org"


async def test_wrong_code_does_not_change_the_address(
    client: AsyncClient,
    session: AsyncSession,
    reader: User,
) -> None:
    """Неверный код тратит попытку и ничего не меняет."""
    code = await confirm_code_for(client, reader, "change_email")
    await client.post(
        f"{ME}/email",
        headers=as_user(reader),
        json={"new_email": "other@shakhbanov.org", "code": code},
    )

    response = await client.post(
        f"{ME}/email/confirm",
        headers=as_user(reader),
        json={"code": "000000"},
    )

    assert response.status_code == 401
    await session.refresh(reader)
    assert reader.email == "reader@shakhbanov.org"


async def test_taken_address_is_indistinguishable_from_a_free_one(
    client: AsyncClient,
    reader: User,
    stranger: User,
) -> None:
    """Кабинет не должен перечислять зарегистрированные адреса.

    Ответ на занятый адрес такой же, как на свободный; владельцу занятого
    уходит письмо о попытке — он узнаёт о ней от нас, а не от того, кто её
    предпринял.
    """
    code = await confirm_code_for(client, reader, "change_email")
    OUTBOX.clear()

    response = await client.post(
        f"{ME}/email",
        headers=as_user(reader),
        json={"new_email": stranger.email, "code": code},
    )

    assert response.status_code == 202
    assert response.json()["new_email"] == stranger.email
    sent = next(letter for letter in OUTBOX if letter["to"] == stranger.email)
    # Кода в письме нет: подтвердить чужой адрес по нему нельзя.
    assert CODE_PATTERN.search(sent["text"]) is None


async def test_resend_waits_out_the_cooldown(client: AsyncClient, reader: User) -> None:
    """Кнопка «отправить ещё раз» не должна наполнять чужой ящик."""
    code = await confirm_code_for(client, reader, "change_email")
    await client.post(
        f"{ME}/email",
        headers=as_user(reader),
        json={"new_email": "again@shakhbanov.org", "code": code},
    )

    response = await client.post(f"{ME}/email/resend", headers=as_user(reader))

    assert response.status_code == 429
    assert response.headers["retry-after"]


async def test_cancel_is_idempotent(client: AsyncClient, reader: User) -> None:
    """Отмена без начатой смены — не ошибка."""
    first = await client.delete(f"{ME}/email", headers=as_user(reader))
    second = await client.delete(f"{ME}/email", headers=as_user(reader))

    assert first.status_code == 204
    assert second.status_code == 204


async def test_email_change_without_confirmation_is_refused(
    client: AsyncClient,
    reader: User,
) -> None:
    """Открытая вкладка сама по себе аккаунт не переносит.

    Почта — это ключ от аккаунта: вход по коду идёт на неё же, и смена адреса
    одним запросом из кабинета превращала бы угнанную сессию в захват.
    """
    response = await client.post(
        f"{ME}/email",
        headers=as_user(reader),
        json={"new_email": "hijack@example.org"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "code_required"
