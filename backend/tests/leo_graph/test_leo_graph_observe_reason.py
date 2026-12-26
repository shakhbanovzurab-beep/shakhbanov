"""Граф Leo: узлы observe и reason."""

from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.completion import Completion
from app.features.leo.graph.events import AgentEvent
from app.features.leo.graph.nodes.observe import observe
from app.features.leo.graph.nodes.reason import reason
from app.features.leo.graph.state import LeoState
from app.features.leo.models import Conversation, Message, SystemPrompt
from tests.leo_fakes import ScriptedLLM, answer, wants
from tests.leo_harness import context, runtime, texts


async def test_observe_builds_system_history_and_question(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    session.add_all(
        [
            Message(conversation_id=conversation.id, role="user", content="Прошлый вопрос"),
            Message(conversation_id=conversation.id, role="assistant", content="Прошлый ответ"),
        ],
    )
    await session.commit()
    await session.refresh(conversation, ["messages"])

    update = await observe(
        LeoState(question="Новый вопрос"),
        runtime(context(session, conversation)),
    )

    roles = [m["role"] for m in update["messages"]]
    assert roles == ["system", "user", "assistant", "user"]
    assert update["messages"][-1]["content"] == "Новый вопрос"


async def test_observe_prefers_prompt_from_admin(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    session.add(SystemPrompt(version=1, is_active=True, content="Промпт из админки"))
    await session.commit()

    update = await observe(LeoState(question="Вопрос"), runtime(context(session, conversation)))

    assert update["messages"][0]["content"] == "Промпт из админки"


async def test_observe_skips_empty_replies(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    session.add(Message(conversation_id=conversation.id, role="assistant", content=""))
    await session.commit()
    await session.refresh(conversation, ["messages"])

    update = await observe(LeoState(question="Вопрос"), runtime(context(session, conversation)))

    assert [m["role"] for m in update["messages"]] == ["system", "user"]


# --- Узел reason ---


async def test_reason_streams_text_and_counts_the_turn(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    llm = ScriptedLLM([answer("Готовый ответ")])
    events: list[AgentEvent] = []

    update = await reason(
        LeoState(question="Вопрос", messages=[{"role": "user", "content": "Вопрос"}]),
        runtime(context(session, conversation, llm=llm), events),
    )

    assert "".join(texts(events, "delta")) == "Готовый ответ"
    assert update["answer"] == "Готовый ответ"
    assert update["steps"] == 1
    assert update["pending"] == []


async def test_reason_collects_requested_tools(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    llm = ScriptedLLM([wants("search_blog", {"query": "STL"})])

    update = await reason(
        LeoState(question="Вопрос", messages=[{"role": "user", "content": "Вопрос"}]),
        runtime(context(session, conversation, llm=llm)),
    )

    assert [call.name for call in update["pending"]] == ["search_blog"]
    assert update["pending"][0].arguments == {"query": "STL"}
    # Ход с вызовами обязан вернуться провайдеру целиком: без него следующий
    # ход не понимает, на что пришёл результат инструмента.
    assert update["messages"][-1]["role"] == "assistant"
    assert update["messages"][-1]["tool_calls"][0]["function"]["name"] == "search_blog"


async def test_reason_does_not_append_plain_answer_to_dialogue(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    llm = ScriptedLLM([answer("Просто ответ")])
    messages = [{"role": "user", "content": "Вопрос"}]

    update = await reason(
        LeoState(question="Вопрос", messages=messages),
        runtime(context(session, conversation, llm=llm)),
    )

    assert "messages" not in update


async def test_reason_accumulates_spend_across_turns(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    llm = ScriptedLLM(
        [Completion(content="Ответ", prompt_tokens=10, completion_tokens=5, cost_usd=0.5)],
    )

    update = await reason(
        LeoState(question="В", messages=[], prompt_tokens=100, completion_tokens=50, cost_usd=1.0),
        runtime(context(session, conversation, llm=llm)),
    )

    assert update["prompt_tokens"] == 110
    assert update["completion_tokens"] == 55
    assert update["cost_usd"] == pytest.approx(1.5)


async def test_reason_reports_thinking_once(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    class Thinking(ScriptedLLM):
        async def stream(self, messages: list[dict[str, Any]], **kwargs: Any) -> Any:
            from app.features.leo.completion import Final, ReasoningDelta

            del messages, kwargs
            yield ReasoningDelta(text="думаю")
            yield ReasoningDelta(text="ещё думаю")
            yield Final(completion=Completion(content="Ответ"))

    events: list[AgentEvent] = []
    await reason(
        LeoState(question="В", messages=[]),
        runtime(context(session, conversation, llm=Thinking([])), events),
    )

    assert texts(events, "step") == ["Думаю…"]


async def test_reason_marks_empty_stream_as_no_completion(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    class Silent(ScriptedLLM):
        async def stream(self, messages: list[dict[str, Any]], **kwargs: Any) -> Any:
            del messages, kwargs
            return
            yield  # pragma: no cover — генератор без единого элемента

    update = await reason(
        LeoState(question="В", messages=[]),
        runtime(context(session, conversation, llm=Silent([]))),
    )

    assert update["stop_reason"] == "no_completion"
    assert update["pending"] == []
