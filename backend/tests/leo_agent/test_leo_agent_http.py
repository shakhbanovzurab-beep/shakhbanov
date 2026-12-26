"""Агент Leo через HTTP: чужие диалоги, квоты, след хода и отзывы."""

from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import RateLimitedError
from app.features.leo.models import Conversation, Message
from app.features.leo.schemas import AskRequest
from app.features.leo.service import GUEST_DAILY_QUESTION_LIMIT, LeoService, Viewer
from app.models import User
from app.shared.enums import Locale
from tests.conftest import as_guest, make_post
from tests.leo_fakes import ScriptedLLM, answer, wants


async def test_conversation_of_another_guest_is_forbidden(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    other = Conversation(anonymous_id="someone-else", locale=Locale.RU)
    session.add(other)
    await session.commit()

    response = await client.get(
        f"/api/v1/leo/threads/{other.id}",
        headers=as_guest("me"),
    )

    assert response.status_code == 403


async def test_unknown_conversation_returns_404(client: AsyncClient) -> None:
    """Опознанный гость на несуществующий диалог получает 404."""
    response = await client.get(
        f"/api/v1/leo/threads/{uuid4()}",
        headers=as_guest("guest-1"),
    )

    assert response.status_code == 404


async def test_request_without_identity_gets_nothing(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Запрос без опознанного обратившегося не видит ни одного диалога.

    Владение проверялось предикатом `anonymous_id == anonymous_id`. У запроса
    без аккаунта и без cookie обе стороны равнялись NULL, SQLAlchemy
    превращала это в `anonymous_id IS NULL`, а диалоги вошедших пользователей
    хранятся именно с пустым `anonymous_id`. Список диалогов отдавал чужие
    переписки — включая переписки администратора — любому запросу без единого
    заголовка.
    """
    session.add_all(
        [
            Conversation(user_id=author.id, locale=Locale.RU, title="Диалог автора"),
            Conversation(anonymous_id="someone-else", locale=Locale.RU, title="Диалог гостя"),
        ],
    )
    await session.commit()

    listing = await client.get("/api/v1/leo/threads")
    assert listing.status_code == 200
    assert listing.json() == []


async def test_guest_cannot_read_a_signed_in_users_dialogue(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Диалог с хозяином-аккаунтом гостю не принадлежит никогда."""
    owned = Conversation(user_id=author.id, locale=Locale.RU, title="Личное")
    session.add(owned)
    await session.commit()

    response = await client.get(
        f"/api/v1/leo/threads/{owned.id}",
        headers=as_guest("guest-1"),
    )

    assert response.status_code == 403


async def test_empty_question_is_rejected(client: AsyncClient) -> None:
    assert (await client.post("/api/v1/leo/messages", json={"question": ""})).status_code == 422


async def test_oversized_question_is_rejected(client: AsyncClient) -> None:
    response = await client.post("/api/v1/leo/messages", json={"question": "а" * 4001})

    assert response.status_code == 422


async def test_quota_limits_guest_questions(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Гостю нельзя жечь бюджет на токены без ограничений."""
    session.add_all(
        [
            Message(conversation_id=conversation.id, role="user", content=f"Вопрос {index}")
            for index in range(GUEST_DAILY_QUESTION_LIMIT)
        ],
    )
    await session.commit()

    service = LeoService(session, ScriptedLLM([answer("Ответ.")]))
    with pytest.raises(RateLimitedError):
        await service.ask(
            AskRequest(question="Ещё вопрос"),
            Locale.RU,
            Viewer(anonymous_id="guest-1"),
        )


async def test_quota_counts_only_user_messages(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    session.add_all(
        [
            Message(conversation_id=conversation.id, role="assistant", content=f"Ответ {index}")
            for index in range(50)
        ],
    )
    await session.commit()

    service = LeoService(session, ScriptedLLM([answer("Готово.")]))
    _, message = await service.ask(
        AskRequest(question="Вопрос", conversation_id=conversation.id),
        Locale.RU,
        Viewer(anonymous_id="guest-1"),
    )

    assert message.content == "Готово."


async def test_turn_is_persisted_with_trace_and_cost(
    session: AsyncSession,
    author: User,
    conversation: Conversation,
) -> None:
    await make_post(session, author, slug="cited", title_ru="Цитируемый")
    llm = ScriptedLLM(
        [wants("search_blog", {"query": "Цитируемый"}), answer("Ответ по материалу.")],
    )

    _, message = await LeoService(session, llm).ask(
        AskRequest(question="Что почитать?", conversation_id=conversation.id),
        Locale.RU,
        Viewer(anonymous_id="guest-1"),
    )

    assert message.prompt_tokens == 180
    assert message.tool_calls[0].tool_name == "search_blog"
    assert message.citations is not None
    assert message.citations[0]["slug"] == "cited"


async def test_negative_feedback_flags_conversation(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    message = Message(conversation_id=conversation.id, role="assistant", content="Плохой ответ")
    session.add(message)
    await session.commit()

    await LeoService(session).leave_feedback(
        message.id,
        Viewer(anonymous_id="guest-1"),
        -1,
        "Ответ не по теме",
        Locale.RU,
    )

    await session.refresh(conversation)
    assert conversation.is_flagged


async def test_usage_stats_summarise_week(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    session.add_all(
        [
            Message(conversation_id=conversation.id, role="user", content="В"),
            Message(conversation_id=conversation.id, role="assistant", content="О", cost_usd=0.02),
        ],
    )
    await session.commit()

    stats = await LeoService(session).usage_stats()

    assert stats.conversations_7d == 1
    assert stats.average_turns == 2.0
    assert stats.cost_usd_7d == 0.02
