"""Журнал действий агента и метрики.

Журнал отвечает на вопрос, который читатель задаёт первым: «что ты поменял в
моём ноутбуке». Поэтому в нём записано, что именно, в каком блоке, что было и
что стало.

И отдельно проверяется противоположное: код читателя не попадает в журнал
приложения. Логи читают походя и хранят иначе — это его данные, ровно как его
реплики в диалоге.
"""

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.metrics import render
from app.features.leo.commands import CommandOutcome
from app.features.leo.graph.nodes.delegate import delegate
from app.features.leo.graph.runner import resume, run
from app.features.leo.graph.state import LeoState, ToolRequest
from app.features.leo.hands import build_hand_tools
from app.features.leo.models import AgentAction, Conversation
from app.shared.enums import Locale
from tests.conftest import as_user
from tests.leo_fakes import ScriptedLLM, answer, wants
from tests.leo_harness import context, conversation, runtime  # noqa: F401
from tests.test_leo_checkpoint import checkpoint_dsn, drain, saver  # noqa: F401
from tests.test_leo_perception import page

ADMIN = "/api/v1/admin"
HANDS = build_hand_tools(Locale.RU)

# Код, которого нет ни в одном другом месте: по нему видно, утёк ли он в лог.
SECRET_CODE = "SELECT unique_marker_9f3a FROM film"
PLAN = "Вписать решение\nЗапустить"


def exercise_page() -> Any:
    """Страница, где текущий блок — задание."""
    return page().model_copy(update={"active_block_id": "b1"})


# --- Что записывается ----------------------------------------------------


async def test_a_refusal_without_the_browser_is_still_logged(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
) -> None:
    """Отказ, для которого браузер не нужен, — тоже действие агента.

    Блока нет в снимке, значит нет и в браузере: инструмент отказывает здесь,
    до прерывания. В журнале это должно остаться — иначе «агент ничего не
    делал» выглядело бы так же, как «агент попробовал и не смог».
    """
    state = LeoState(
        page=exercise_page(),
        pending=[
            ToolRequest(
                call_id="1",
                name="write_code",
                arguments={"block_id": "нет-такого", "code": "x"},
            ),
        ],
    )

    command = await delegate(
        state,
        runtime(context(session, conversation, client_tools=HANDS)),
    )

    assert command.update is not None
    recorded = command.update["actions"]
    assert [item.action for item in recorded] == ["write_code"]
    assert recorded[0].ok is False
    assert recorded[0].block_id == "нет-такого"


async def test_the_action_log_reaches_the_database(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: Any,  # noqa: F811
) -> None:
    """Журнал сохраняется вместе с репликой, а не по ходу дела."""
    from app.features.leo.agent import persist_turn

    llm = ScriptedLLM(
        [
            answer(PLAN),
            wants("write_code", {"block_id": "b1", "code": SECRET_CODE}),
            answer("Вписал."),
        ],
    )
    ctx = lambda: context(session, conversation, llm=llm, client_tools=HANDS)  # noqa: E731

    await drain(run(conversation, "Впиши решение", ctx(), saver, exercise_page()))
    events = await drain(
        resume(
            conversation,
            CommandOutcome(ok=True, note="Код записан.", code=SECRET_CODE),
            ctx(),
            saver,
        ),
    )

    outcome = events[-1].outcome
    assert outcome is not None
    assert [item.action for item in outcome.actions] == ["write_code"]
    assert outcome.actions[0].after == SECRET_CODE
    assert outcome.actions[0].block_id == "b1"

    user_message, assistant_message = persist_turn(conversation, "Впиши решение", outcome)
    session.add_all([user_message, assistant_message])
    await session.commit()

    stored = list(
        (
            await session.scalars(
                select(AgentAction).where(AgentAction.conversation_id == conversation.id),
            )
        ).all(),
    )
    assert [item.action for item in stored] == ["write_code"]
    assert stored[0].after == SECRET_CODE
    assert stored[0].ok is True


async def test_a_refused_command_is_logged_as_failed(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: Any,  # noqa: F811
) -> None:
    """Отказ читателя — тоже действие, и он должен быть виден в журнале."""
    llm = ScriptedLLM(
        [answer(PLAN), wants("write_code", {"block_id": "b1", "code": "x"}), answer("Не стал.")],
    )
    ctx = lambda: context(session, conversation, llm=llm, client_tools=HANDS)  # noqa: E731

    await drain(run(conversation, "Впиши", ctx(), saver, exercise_page()))
    events = await drain(
        resume(conversation, CommandOutcome(ok=False, note="читатель не разрешил"), ctx(), saver),
    )

    outcome = events[-1].outcome
    assert outcome is not None
    assert outcome.actions[0].ok is False
    assert "не разрешил" in outcome.actions[0].note


# --- Код читателя не течёт в логи ----------------------------------------


async def test_the_readers_code_never_reaches_the_application_log(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: Any,  # noqa: F811
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Логи читают походя и хранят иначе — это данные читателя, а не наши."""
    llm = ScriptedLLM(
        [
            answer(PLAN),
            wants("write_code", {"block_id": "b1", "code": SECRET_CODE}),
            answer("Вписал."),
        ],
    )
    ctx = lambda: context(session, conversation, llm=llm, client_tools=HANDS)  # noqa: E731

    with caplog.at_level("DEBUG"):
        await drain(run(conversation, "Впиши", ctx(), saver, exercise_page()))
        await drain(
            resume(
                conversation,
                CommandOutcome(ok=True, note="Код записан.", code=SECRET_CODE),
                ctx(),
                saver,
            ),
        )

    assert "unique_marker_9f3a" not in caplog.text


# --- Метрики -------------------------------------------------------------


def test_stops_are_counted_by_their_reason() -> None:
    """Общий счётчик неудач скрыл бы, заклинил дебаг или задача была большой."""
    from app.core.metrics import observe_leo_turn

    observe_leo_turn(stop_reason="debug_budget", steps=4, debug_rounds=4, cost_usd=0.02)
    body, _ = render()

    assert b'outcome="debug_budget"' in body


def test_a_finished_turn_is_counted_as_answered() -> None:
    from app.core.metrics import observe_leo_turn

    observe_leo_turn(stop_reason=None, steps=2, debug_rounds=0, cost_usd=0.01)
    body, _ = render()

    assert b'outcome="answered"' in body


def test_node_latency_is_measured_per_node() -> None:
    from app.core.metrics import observe_leo_node

    observe_leo_node("verify", 0.05)
    body, _ = render()

    assert b'node="verify"' in body


# --- Админка -------------------------------------------------------------


async def test_the_admin_sees_what_the_agent_changed(
    client: AsyncClient,
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    admin: Any,
) -> None:
    from datetime import UTC, datetime

    session.add(
        AgentAction(
            conversation_id=conversation.id,
            created_at=datetime.now(UTC),
            action="write_code",
            block_id="b1",
            ok=True,
            note="Код записан.",
            before="SELECT 1",
            after=SECRET_CODE,
        ),
    )
    await session.commit()

    response = await client.get(f"{ADMIN}/leo/actions", headers=as_user(admin))

    assert response.status_code == 200
    body = response.json()
    assert body[0]["action"] == "write_code"
    assert body[0]["before"] == "SELECT 1"
    assert body[0]["after"] == SECRET_CODE


async def test_the_action_log_is_closed_to_everyone_else(client: AsyncClient) -> None:
    """Журнал показывает содержимое чужого ноутбука."""
    response = await client.get(f"{ADMIN}/leo/actions")

    assert response.status_code in {401, 403}
