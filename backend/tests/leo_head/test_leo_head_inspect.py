"""Голова агента: разбор результата."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.graph.nodes.inspect import active_id, advance, classify, inspect, moves
from app.features.leo.graph.state import LeoState, PlanStep
from app.features.leo.models import Conversation
from app.features.leo.schemas import TraceStep
from tests.leo_harness import context, runtime
from tests.leo_head.conftest import seen


def test_calls_are_classified_by_what_they_are() -> None:
    assert classify("run_block") == "run"
    assert classify("check_exercise") == "check"
    assert classify("write_code") == "edit"
    assert classify("navigate") == "move"
    assert classify("get_block") == "read"
    assert classify("search_blog") == "read"
    assert classify("что-то_новое") == "other"


def test_plan_advances_only_on_success() -> None:
    steps = [
        PlanStep(id=1, text="раз", status="active"),
        PlanStep(id=2, text="два"),
    ]

    moved = advance(steps, [seen("run_block")])
    assert [step.status for step in moved] == ["done", "active"]

    # Шаг, на котором сорвалось, остаётся текущим: на нём и разбираться.
    stuck = advance(steps, [seen("run_block", ok=False)])
    assert [step.status for step in stuck] == ["active", "pending"]


def test_an_edit_alone_does_not_close_a_plan_step() -> None:
    """Написанный код — это обещание, а не сделанный шаг (§13).

    Практическое следствие важнее формального: двигай план каждая удавшаяся
    правка, и цикл «поправил, запустил, упало» сбрасывал бы счёт дебага на шаг
    перед каждым падением — предел §7 не сработал бы никогда.
    """
    assert moves([seen("write_code", kind="edit")]) is False
    assert moves([seen("run_block")]) is True
    assert moves([seen("run_block", ok=False)]) is False


def test_the_active_step_marks_movement() -> None:
    """Движение считается по текущему шагу, а не по числу пройденных."""
    steps = [PlanStep(id=1, text="раз", status="active"), PlanStep(id=2, text="два")]

    assert active_id(steps) == 1
    assert active_id(advance(steps, [seen("run_block")])) == 2


async def test_inspect_counts_runs_and_debug_rounds(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    state = LeoState(
        trace=[
            TraceStep(label="run_block: статус error", tool="run_block", is_error=True),
        ],
        plan=[PlanStep(id=1, text="запустить", status="active")],
    )

    update = await inspect(state, runtime(context(session, conversation)))

    assert update["runs"] == 1
    assert update["debug_rounds"] == 1
    assert update["failures_in_row"] == 1
    assert update["observations"][0].kind == "run"
    assert update["observations"][0].ok is False
    # План не двинулся: шаг не удался.
    assert update["plan"][0].status == "active"


async def test_inspect_resets_the_failure_streak_on_success(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    state = LeoState(
        failures_in_row=2,
        trace=[TraceStep(label="run_block: статус success", tool="run_block")],
    )

    update = await inspect(state, runtime(context(session, conversation)))

    assert update["failures_in_row"] == 0
    assert update["debug_on_step"] == 0


async def test_inspect_only_reads_what_is_new(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Разобранное второй раз не считается: иначе счётчики росли бы сами."""
    state = LeoState(
        trace=[TraceStep(label="поиск: 3", tool="search_blog")],
        inspected=1,
    )

    update = await inspect(state, runtime(context(session, conversation)))

    assert update == {"inspected": 1}
