"""Оперативные уведомления владельцу в Telegram.

События сайта — регистрация, удаление аккаунта, комментарий, попытка
злоупотребления — до этого канала жили только в журнале. Журнал никто не
читает в ту минуту, когда событие произошло, поэтому тесты здесь проверяют не
формат сообщения, а то, что сообщение вообще случается на каждом событии.
"""

import re

import pytest
from httpx import AsyncClient
from pydantic import SecretStr

from app.core.config import settings
from app.models import User
from tests.conftest import OUTBOX, as_user

AUTH = "/api/v1/auth"
ME = "/api/v1/me"
PASSWORD = "Очень-Надёжный-Пароль-7"
CREDENTIALS = {
    "email": "reader@example.com",
    "password": PASSWORD,
    "display_name": "Читатель",
    "accepted_terms": True,
}
CODE_PATTERN = re.compile(r"\b(\d{6})\b")


@pytest.fixture(autouse=True)
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    """Канал настроен: без токена и чата отправка выключена по смыслу."""
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr("42:secret"))
    monkeypatch.setattr(settings, "telegram_chat_id", "-1002557959491")


async def register_and_confirm(client: AsyncClient) -> None:
    """Заводит аккаунт и подтверждает почту кодом из письма."""
    await client.post(f"{AUTH}/register", json=CREDENTIALS)
    found = CODE_PATTERN.search(OUTBOX[0]["text"])
    assert found is not None
    await client.post(
        f"{AUTH}/code",
        json={"email": CREDENTIALS["email"], "code": found.group(1)},
    )


async def delete_code_for(client: AsyncClient, user: User) -> str:
    """Запрашивает код подтверждения удаления и достаёт его из письма.

    Нужен аккаунтам без пароля: подтверждать удаление им нечем, кроме кода на
    собственный адрес, — и это единственный способ вообще дойти до удаления.
    """
    OUTBOX.clear()
    response = await client.post(
        f"{ME}/confirm-code",
        headers=as_user(user),
        json={"purpose": "delete_account"},
    )
    assert response.status_code == 202, response.text
    found = CODE_PATTERN.search(OUTBOX[-1]["text"])
    assert found is not None
    return found.group(1)
