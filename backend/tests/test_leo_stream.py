"""Поток ответа: опознаватель гостя и отказ, который видно.

Два отказа здесь связаны одной причиной — заголовки потока уходят раньше, чем
работает тело обработчика, — и проявлялись как одна жалоба: «ответ пропадает».

Первое: cookie с опознавателем гостя ставилась внутри генератора, а FastAPI
собирает заголовки потокового ответа до того, как начнёт тянуть из генератора
события. `Set-Cookie` не уходил вовсе, браузер на следующем вопросе приходил
уже другим гостем, и собственный диалог становился ему чужим.

Второе: отказ, поднятый после начала потока, обрывал соединение молча. Читатель
видел 200 без единого байта: вопрос отправлен, ожидание крутится, ответа нет и
причины нет.
"""

import json

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.models import Conversation
from app.shared.anonymous import ANONYMOUS_COOKIE
from app.shared.enums import Locale
from tests.conftest import as_guest

API = "/api/v1/leo"


@pytest.fixture
def ask() -> dict[str, str]:
    """Самый дешёвый вопрос: до модели дело всё равно не дойдёт."""
    return {"question": "Вопрос"}


async def test_stream_gives_the_guest_an_identity(
    client: AsyncClient,
    ask: dict[str, str],
) -> None:
    """Браузер без cookie получает опознавателя вместе с ответом.

    Без этого каждый следующий вопрос приходил бы от нового гостя, и диалог,
    заведённый секунду назад, оказывался бы чужим.
    """
    response = await client.post(f"{API}/stream", json=ask)

    assert response.status_code == 200
    assert ANONYMOUS_COOKIE in response.cookies


async def test_stream_keeps_the_conversation_of_its_own_guest(
    client: AsyncClient,
    ask: dict[str, str],
) -> None:
    """Второй вопрос продолжает тот же диалог, а не упирается в чужой.

    Это и есть проверка исходной поломки целиком: опознаватель, выданный в
    первом ответе, обязан работать во втором запросе.
    """
    first = await client.post(f"{API}/stream", json=ask)
    conversation_id = _conversation_id(first.text)

    second = await client.post(
        f"{API}/stream",
        json={**ask, "conversation_id": conversation_id},
    )

    assert "чужой диалог" not in second.text
    assert _conversation_id(second.text) == conversation_id


async def test_refusal_comes_as_a_reply_not_as_an_empty_stream(
    client: AsyncClient,
    session: AsyncSession,
    ask: dict[str, str],
) -> None:
    """Чужой диалог — это отказ словами, а не оборванное соединение."""
    stranger = Conversation(anonymous_id="someone-else", locale=Locale.RU)
    session.add(stranger)
    await session.commit()

    response = await client.post(
        f"{API}/stream",
        json={**ask, "conversation_id": str(stranger.id)},
        headers=as_guest("me"),
    )

    assert response.status_code == 200
    assert response.text != ""
    assert "event: block" in response.text
    assert "event: done" in response.text
    assert "чужой диалог" in _said(response.text)


def _said(stream: str) -> str:
    """Текст реплик из потока: события несут JSON, а не готовую строку."""
    parts: list[str] = []
    for line in stream.splitlines():
        if line.startswith("data: ") and '"block"' in line:
            parts.append(json.loads(line[len("data: ") :])["block"].get("text", ""))
    return "\n".join(parts)


def _conversation_id(stream: str) -> str:
    """Идентификатор диалога из первого события потока."""
    for line in stream.splitlines():
        if line.startswith("data: ") and "conversation_id" in line:
            return str(json.loads(line[len("data: ") :])["conversation_id"])
    raise AssertionError(f"в потоке нет события conversation:\n{stream[:400]}")
