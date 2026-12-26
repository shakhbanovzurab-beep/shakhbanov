"""Голова агента: проверка и то, что видит читатель."""

import time
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.nodes.respond import done_in_lab, stopped_note
from app.features.leo.graph.nodes.verify import NUDGE, unproven, verify
from app.features.leo.graph.state import ActionRecord, LeoState, PlanStep
from app.features.leo.models import Conversation
from app.shared.enums import Locale
from tests.leo_fakes import ScriptedLLM
from tests.leo_harness import context, runtime, texts
from tests.leo_head.conftest import seen


def test_written_but_never_run_is_unproven() -> None:
    """Самый дорогой способ соврать читателю: написать код и объявить решённым."""
    assert unproven(LeoState(observations=[seen("write_code", kind="edit")])) is True
    assert (
        unproven(
            LeoState(observations=[seen("write_code", kind="edit"), seen("run_block", kind="run")]),
        )
        is False
    )
    # Второй раз возвращать не будем: это спор с моделью вместо ответа.
    assert unproven(LeoState(observations=[seen("write_code", kind="edit")], pushbacks=1)) is False


async def test_verify_sends_unproven_work_back(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    state = LeoState(answering=True, observations=[seen("write_code", kind="edit")])

    command = await verify(state, runtime(context(session, conversation)))

    assert command.goto == "reason"
    assert command.update is not None
    assert command.update["pushbacks"] == 1
    assert command.update["messages"][-1]["content"] == NUDGE(Locale.RU)


async def test_verify_lets_a_proven_answer_through(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    state = LeoState(
        answering=True,
        observations=[seen("write_code", kind="edit"), seen("check_exercise", kind="check")],
    )

    command = await verify(state, runtime(context(session, conversation)))

    assert command.goto == "respond"


async def test_verify_returns_to_the_model_after_tools(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    command = await verify(LeoState(answering=False), runtime(context(session, conversation)))

    assert command.goto == "reason"


async def test_verify_honours_a_reason_already_named(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    events: list[Any] = []

    command = await verify(
        LeoState(stop_reason="repeat"),
        runtime(context(session, conversation), events),
    )

    assert command.goto == "respond"
    assert "повторяется" in texts(events, "step")[0]


async def test_verify_stops_on_an_exhausted_limit(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    state = LeoState(answering=True, runs=settings.leo_max_runs)

    command = await verify(state, runtime(context(session, conversation)))

    assert command.goto == "respond"
    assert command.update == {"stop_reason": "run_budget"}


async def test_time_budget_stops_a_long_task(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Ход, идущий дольше положенного, читателю уже не нужен."""
    long_ago = LeoContext(
        session=session,
        llm=ScriptedLLM([]),
        locale=Locale.RU,
        toolbox={},
        conversation=conversation,
        started=time.perf_counter() - settings.leo_turn_seconds - 1,
    )

    command = await verify(LeoState(answering=True), runtime(long_ago))

    assert command.update == {"stop_reason": "time_budget"}


# --- Что видит читатель --------------------------------------------------


def test_a_finished_turn_says_nothing_extra() -> None:
    assert stopped_note(LeoState(), Locale.RU) == ""


def test_a_turn_without_an_answer_reports_the_work() -> None:
    """Оборвавшийся ход отчитывается о сделанном, а не о ненайденном.

    Общая заглушка про материалы блога тут и неверна, и обидна: агент писал
    код и запускал его, а читателю сообщали, что в блоге ничего не нашлось.
    """
    state = LeoState(
        actions=[
            ActionRecord(action="run_block", block_id="b1", ok=True, note="запустил «Отмены»"),
            ActionRecord(action="get_block", block_id="b1", ok=True, note="посмотрел блок"),
            ActionRecord(action="check_exercise", block_id="b1", ok=False, note="не зачтено"),
        ],
    )

    report = done_in_lab(state, Locale.RU)

    assert "запустил «Отмены»" in report
    # Осмотр в отчёт не идёт: читателю важно сделанное, а не просмотренное.
    assert "посмотрел блок" not in report
    # Неудавшееся — тоже не отчёт о работе.
    assert "не зачтено" not in report


def test_a_turn_that_did_nothing_has_nothing_to_report() -> None:
    assert done_in_lab(LeoState(), Locale.RU) == ""


def test_a_stopped_turn_explains_itself() -> None:
    note = stopped_note(
        LeoState(
            stop_reason="debug_budget",
            steps=5,
            runs=3,
            plan=[
                PlanStep(id=1, text="раз", status="done"),
                PlanStep(id=2, text="два", status="active"),
            ],
        ),
        Locale.RU,
    )

    assert "починить" in note
    assert "Ходов — 5" in note
    assert "запусков кода — 3" in note
    assert "1 из 2" in note
