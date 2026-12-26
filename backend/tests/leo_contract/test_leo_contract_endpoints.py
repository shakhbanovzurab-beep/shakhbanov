"""Контракт сообщений Leo: песочница и эндпоинты контракта."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.models import Conversation, Message
from app.features.leo.sandbox import SandboxService
from app.models import User
from app.shared.enums import Locale
from tests.conftest import as_guest, as_user
from tests.leo_contract.conftest import API


async def test_sandbox_refuses_without_isolated_environment() -> None:
    """Исполнение присланного кода в процессе API недопустимо."""
    result = await SandboxService().run("python", "print('привет')")

    assert result.status == "unavailable"
    assert "песочница" in result.stdout.lower()
    assert result.artifacts == []


async def test_sandbox_endpoint_returns_contract_shape(
    client: AsyncClient,
    author: User,
) -> None:
    response = await client.post(
        f"{API}/run",
        json={"lang": "python", "code": "print(1)", "block_id": "b_3"},
        headers=as_user(author),
    )

    body = response.json()
    assert response.status_code == 200
    assert set(body) == {"status", "stdout", "elapsed_ms", "artifacts"}


async def test_sandbox_runs_for_a_guest(client: AsyncClient) -> None:
    """Исполнение кода открыто и без аккаунта — как на витрине лаборатории.

    Разделение даёт владелец, а не вход: гостя опознаёт cookie, песочница у
    него своя, квоты считаются по нему же. Требовать регистрацию ради запуска
    примера из статьи значило бы закрыть саму статью.
    """
    response = await client.post(f"{API}/run", json={"lang": "python", "code": "print(1)"})

    assert response.status_code == 200
    assert set(response.json()) == {"status", "stdout", "elapsed_ms", "artifacts"}


async def test_sandbox_rejects_unknown_language(client: AsyncClient, author: User) -> None:
    response = await client.post(
        f"{API}/run",
        json={"lang": "bash", "code": "ls"},
        headers=as_user(author),
    )

    assert response.status_code == 422


async def test_sandbox_limits_match_contract() -> None:
    limits = SandboxService.limits()

    assert limits["Таймаут Python"] == "30 с"
    assert limits["Таймаут SQL"] == "10 с"


# --- Эндпоинты контракта ---


async def test_threads_endpoint_lists_dialogues(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    session.add(Conversation(anonymous_id="guest-1", locale=Locale.RU, title="Первый"))
    await session.commit()

    response = await client.get(f"{API}/threads", headers=as_guest("guest-1"))

    body = response.json()
    assert response.status_code == 200
    assert body[0]["title"] == "Первый"
    assert set(body[0]) == {"id", "title", "updated_at", "total_tokens"}


async def test_feedback_endpoint_accepts_contract_payload(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    conversation = Conversation(anonymous_id="guest-1", locale=Locale.RU)
    session.add(conversation)
    await session.commit()
    message = Message(conversation_id=conversation.id, role="assistant", content="Ответ")
    session.add(message)
    await session.commit()

    response = await client.post(
        f"{API}/feedback",
        json={"message_id": str(message.id), "rating": -1, "reason": "Ответ не по теме"},
        headers=as_guest("guest-1"),
    )

    assert response.status_code == 204
    await session.refresh(conversation)
    assert conversation.is_flagged


async def test_feedback_rejects_broken_identifier(client: AsyncClient) -> None:
    response = await client.post(f"{API}/feedback", json={"message_id": "не-uuid", "rating": 1})

    assert response.status_code == 404


async def test_cancel_answers_when_there_is_nothing_to_stop(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """«Стоп» по законченному диалогу — не ошибка.

    Читатель мог нажать кнопку ровно тогда, когда ход и сам дошёл до ответа, и
    отвечать ему отказом за это незачем.
    """
    conversation = Conversation(anonymous_id="guest-stop", locale=Locale.RU)
    session.add(conversation)
    await session.commit()

    response = await client.post(
        f"{API}/cancel",
        json={"conversation_id": str(conversation.id)},
        headers=as_guest("guest-stop"),
    )

    assert response.status_code == 200
    assert response.json() == {"message_id": None}


async def test_cancel_refuses_someone_elses_dialogue(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Чужой ход не остановить: поток агента принадлежит своему читателю."""
    conversation = Conversation(anonymous_id="guest-owner", locale=Locale.RU)
    session.add(conversation)
    await session.commit()

    response = await client.post(
        f"{API}/cancel",
        json={"conversation_id": str(conversation.id)},
        headers=as_guest("guest-stranger"),
    )

    assert response.status_code == 403
