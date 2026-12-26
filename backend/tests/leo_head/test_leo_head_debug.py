"""Голова агента: гипотеза, круги между блоками и счёт дебага на шаг плана."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.leo.completion import Completion, ToolInvocation
from app.features.leo.graph import limits
from app.features.leo.graph.nodes.inspect import inspect
from app.features.leo.graph.nodes.reason import hypothesis_of
from app.features.leo.graph.nodes.respond import stopped_note
from app.features.leo.graph.state import ActionRecord, LeoState, PlanStep
from app.features.leo.models import Conversation
from app.features.leo.schemas import TraceStep
from app.shared.enums import Locale
from tests.leo_harness import context, runtime


def guessing(words: str, *, calls: bool = True) -> Completion:
    """Ход модели со словами и, при желании, с вызовом инструмента."""
    tools = [ToolInvocation(call_id="1", name="write_code", arguments={})] if calls else []
    return Completion(content=words, tool_calls=tools)


def test_a_hypothesis_is_the_words_written_before_the_fix() -> None:
    """Отдельного инструмента для гипотезы нет и не нужно.

    §7 требует сформулировать её словами и положить в состояние и в трассу.
    Слова, которые модель пишет перед правкой, и есть гипотеза.
    """
    state = LeoState(debug_on_step=1)

    assert hypothesis_of(state, guessing("Похоже, колонка зовётся иначе.\nСмотрю схему.")) == (
        "Похоже, колонка зовётся иначе."
    )


def test_words_outside_a_debug_round_are_an_answer() -> None:
    """Вне круга дебага текст модели — ответ читателю, а не разбор падения."""
    assert hypothesis_of(LeoState(debug_on_step=0), guessing("Вот что вышло.")) == ""


def test_a_final_answer_does_not_overwrite_the_hypothesis() -> None:
    """Ход без вызовов — это ответ, и гипотезу он не заменяет."""
    state = LeoState(debug_on_step=2, hypothesis="Дело в фильтре по дате")

    assert hypothesis_of(state, guessing("Готово.", calls=False)) == "Дело в фильтре по дате"


def test_an_unproven_hypothesis_reaches_the_reader() -> None:
    """Остановившись, не починив, агент говорит, на чём остановился."""
    state = LeoState(stop_reason="debug_budget", hypothesis="Дело в часовом поясе", steps=7)

    assert "Непроверенная гипотеза: Дело в часовом поясе" in stopped_note(state, Locale.RU)


# --- Круги между блоками (§9) --------------------------------------------


def acted(action: str, block: str, *, ok: bool = True) -> ActionRecord:
    """Действие агента в блоке — то, по чему считаются круги."""
    return ActionRecord(action=action, block_id=block, ok=ok)


def test_walking_between_two_blocks_without_result_is_circling() -> None:
    """Блоки меняются, а дело — нет."""
    state = LeoState(actions=[acted("write_code", block) for block in ("b1", "b2", "b1", "b2")])

    assert limits.circling(state) is True


def test_two_languages_in_turn_are_not_circling() -> None:
    """§6 прямо называет задачу на два языка обычным делом.

    SQL готовит витрину, Python строит по ней график: хождение между блоками
    здесь — работа, и удавшийся запуск это доказывает.
    """
    state = LeoState(
        actions=[
            acted("write_code", "sql"),
            acted("run_block", "sql"),
            acted("write_code", "py"),
            acted("run_block", "py"),
        ],
    )

    assert limits.circling(state) is False


def test_a_failed_run_does_not_excuse_circling() -> None:
    """Запуск, который не удался, ничего не доказывает."""
    state = LeoState(
        actions=[
            acted("write_code", "b1"),
            acted("run_block", "b2", ok=False),
            acted("write_code", "b1"),
            acted("run_block", "b2", ok=False),
        ],
    )

    assert limits.circling(state) is True


def test_three_blocks_are_a_detour_not_a_circle() -> None:
    """Круг — это ровно два блока."""
    state = LeoState(actions=[acted("write_code", b) for b in ("b1", "b2", "b3", "b1")])

    assert limits.circling(state) is False


def test_a_short_walk_is_not_a_circle() -> None:
    """Один переход туда и обратно от обычной работы не отличить."""
    assert (
        limits.circling(LeoState(actions=[acted("write_code", b) for b in ("b1", "b2")])) is False
    )


def test_a_replanned_turn_does_not_answer_for_old_circles() -> None:
    """Метания были про прежний план; вменять их новому незачем."""
    state = LeoState(
        actions=[acted("write_code", b) for b in ("b1", "b2", "b1", "b2")],
        circle_from=4,
    )

    assert limits.circling(state) is False


async def test_a_successful_fix_does_not_reset_the_step_debug_count(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Цикл «поправил, запустил, упало» — это один счёт, а не три обнуления."""
    state = LeoState(
        plan=[PlanStep(id=1, text="решить", status="active")],
        debug_on_step=2,
        trace=[TraceStep(label="Код записан", tool="write_code")],
    )

    update = await inspect(state, runtime(context(session, conversation)))

    assert update["debug_on_step"] == 2


async def test_a_moving_plan_resets_the_step_debug_count(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """А движение плана — сбрасывает: следующий шаг чинят с чистого счёта."""
    state = LeoState(
        plan=[PlanStep(id=1, text="решить", status="active"), PlanStep(id=2, text="проверить")],
        debug_on_step=3,
        trace=[TraceStep(label="статус success", tool="run_block")],
    )

    update = await inspect(state, runtime(context(session, conversation)))

    assert update["debug_on_step"] == 0


def test_debugging_one_step_forever_is_stopped() -> None:
    """§7 ограничивает дебаг не только на задачу, но и на шаг плана."""
    state = LeoState(debug_on_step=settings.leo_max_debug_per_step)

    assert limits.exhausted(state, elapsed=0.0) == "debug_on_step"
