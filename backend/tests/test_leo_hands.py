"""Руки агента: правка кода, запуск, проверка — и подтверждения.

Главная проверка здесь не «команда собралась», а «агент довёл задание до
вердикта, не выдумав ни одного шага»: вписал, запустил, увидел результат,
отправил на проверку и получил разбор по пунктам. Ровно этот сценарий стоит
первым в критериях приёмки.
"""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.commands import (
    AppendCellCommand,
    CheckExerciseCommand,
    CommandOutcome,
    DeleteCellCommand,
    EditCellRangeCommand,
    ResetBlockCommand,
    RunAllCommand,
    RunBlockCommand,
    WriteCodeCommand,
)
from app.features.leo.graph.runner import resume, run
from app.features.leo.hands import build_hand_tools
from app.features.leo.models import Conversation
from app.features.leo.tools import ToolResult
from app.shared.enums import Locale
from tests.leo_fakes import ScriptedLLM, answer, wants
from tests.leo_harness import context, conversation  # noqa: F401
from tests.test_leo_checkpoint import checkpoint_dsn, drain, saver  # noqa: F401
from tests.test_leo_perception import notebook_block, page

HANDS = build_hand_tools(Locale.RU)

# План, который модель отдаёт первым ходом: на странице есть блоки, значит
# есть чем действовать, и узел `plan` спрашивает его до всякого действия.
PLAN = "Вписать решение\nЗапустить\nОтправить на проверку"


def exercise_page() -> Any:
    """Страница, где текущий блок — задание на SQL."""
    return page().model_copy(update={"active_block_id": "b1"})


# --- Сборка команд -------------------------------------------------------


def test_write_code_targets_the_named_block() -> None:
    built = HANDS["write_code"].build(page(), {"block_id": "b1", "code": "SELECT 1"})

    assert isinstance(built, WriteCodeCommand)
    assert built.block_id == "b1"
    assert built.cell_id is None


def test_write_code_falls_back_to_the_current_block() -> None:
    """«Впиши сюда» относится к тому блоку, с которым читатель работал."""
    built = HANDS["write_code"].build(page(), {"code": "print(1)"})

    assert isinstance(built, WriteCodeCommand)
    assert built.block_id == "b2"


def test_write_code_refuses_an_empty_body() -> None:
    built = HANDS["write_code"].build(page(), {"block_id": "b1", "code": "   "})

    assert isinstance(built, ToolResult)
    assert "Пустой код" in built.content


def test_write_code_refuses_an_unknown_cell() -> None:
    built = HANDS["write_code"].build(
        page(),
        {"block_id": "b2", "code": "x = 1", "cell_id": "нет-такой"},
    )

    assert isinstance(built, ToolResult)
    assert "Есть: c1, c2" in built.content


def test_write_code_refuses_a_body_longer_than_the_sandbox_accepts() -> None:
    built = HANDS["write_code"].build(page(), {"block_id": "b1", "code": "x" * 20_001})

    assert isinstance(built, ToolResult)
    assert "длиннее" in built.content


def test_edit_cell_range_targets_named_lines() -> None:
    built = HANDS["edit_cell_range"].build(
        page(),
        {
            "block_id": "b2",
            "cell_id": "c1",
            "first_line": 1,
            "last_line": 1,
            "replacement": "x = 7",
        },
    )

    assert isinstance(built, EditCellRangeCommand)
    assert (built.first_line, built.last_line) == (1, 1)


def test_edit_cell_range_refuses_an_inverted_span() -> None:
    built = HANDS["edit_cell_range"].build(
        page(),
        {"block_id": "b2", "cell_id": "c1", "first_line": 5, "last_line": 2, "replacement": ""},
    )

    assert isinstance(built, ToolResult)
    assert "наизнанку" in built.summary


def test_edit_cell_range_refuses_a_line_that_does_not_exist() -> None:
    """Ячейка из одной строки — правка десятой строки в ней невозможна."""
    built = HANDS["edit_cell_range"].build(
        page(),
        {"block_id": "b2", "cell_id": "c1", "first_line": 10, "last_line": 10, "replacement": "x"},
    )

    assert isinstance(built, ToolResult)
    assert "строк" in built.content


def test_append_cell_only_makes_sense_in_a_notebook() -> None:
    assert isinstance(HANDS["append_cell"].build(page(), {"block_id": "b2"}), AppendCellCommand)

    refused = HANDS["append_cell"].build(page(), {"block_id": "b1"})
    assert isinstance(refused, ToolResult)
    assert "ячеек нет" in refused.content


def test_append_cell_defaults_to_code() -> None:
    built = HANDS["append_cell"].build(page(), {"block_id": "b2", "source": "x = 1"})

    assert isinstance(built, AppendCellCommand)
    assert built.kind == "code"


def test_delete_cell_checks_the_cell_exists() -> None:
    assert isinstance(
        HANDS["delete_cell"].build(page(), {"block_id": "b2", "cell_id": "c1"}),
        DeleteCellCommand,
    )

    refused = HANDS["delete_cell"].build(page(), {"block_id": "b2", "cell_id": "c9"})
    assert isinstance(refused, ToolResult)


def test_run_block_and_run_all() -> None:
    assert isinstance(HANDS["run_block"].build(page(), {"block_id": "b1"}), RunBlockCommand)
    assert isinstance(HANDS["run_all"].build(page(), {"block_id": "b2"}), RunAllCommand)

    refused = HANDS["run_all"].build(page(), {"block_id": "b1"})
    assert isinstance(refused, ToolResult)
    assert "запускать по очереди нечего" in refused.content


def test_check_exercise_only_on_an_exercise() -> None:
    assert isinstance(
        HANDS["check_exercise"].build(page(), {"block_id": "b1"}),
        CheckExerciseCommand,
    )

    refused = HANDS["check_exercise"].build(page(), {"block_id": "b2"})
    assert isinstance(refused, ToolResult)
    assert "зачитывать в нём нечего" in refused.content


def test_reset_block_builds_a_command() -> None:
    assert isinstance(HANDS["reset_block"].build(page(), {"block_id": "b1"}), ResetBlockCommand)


def test_commands_refuse_a_block_that_is_gone() -> None:
    """Снимок страницы уже здесь: спрашивать браузер о том, чего нет, незачем."""
    for name in ("write_code", "run_block", "check_exercise", "reset_block"):
        built = HANDS[name].build(page(), {"block_id": "нет-такого", "code": "x"})
        assert isinstance(built, ToolResult), name
        assert "Есть: b1, b2" in built.content


def test_commands_admit_they_see_no_page() -> None:
    built = HANDS["run_block"].build(None, {"block_id": "b1"})

    assert isinstance(built, ToolResult)
    assert "не приехал" in built.content


# --- Сценарий целиком ----------------------------------------------------


async def test_agent_writes_runs_and_checks_without_inventing_a_step(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: Any,  # noqa: F811
) -> None:
    """Три команды подряд, каждая — со своей квитанцией.

    Между ними граф останавливается и ждёт браузер: сказать «решил» до
    вердикта агент не может, потому что вердикт приходит только оттуда.
    """
    llm = ScriptedLLM(
        [
            answer(PLAN),
            wants("write_code", {"block_id": "b1", "code": "SELECT 1"}),
            wants("run_block", {"block_id": "b1"}),
            wants("check_exercise", {"block_id": "b1"}),
            answer("Задание зачтено: вердикт correct."),
        ],
    )
    receipts = [
        CommandOutcome(ok=True, note="Код записан."),
        CommandOutcome(ok=True, note="Выполнил.\nстатус success\nтаблица: колонки name; строк 5"),
        CommandOutcome(ok=True, note="вердикт correct, зачтено 100%"),
    ]
    ctx = lambda: context(session, conversation, llm=llm, client_tools=HANDS)  # noqa: E731

    events = await drain(run(conversation, "Реши это задание", ctx(), saver, exercise_page()))
    commands = [event.payload["command"]["type"] for event in events if event.kind == "command"]

    for receipt in receipts:
        events = await drain(resume(conversation, receipt, ctx(), saver))
        commands += [
            event.payload["command"]["type"] for event in events if event.kind == "command"
        ]

    assert commands == ["write_code", "run_block", "check_exercise"]

    outcome = events[-1].outcome
    assert outcome is not None
    assert outcome.answer == "Задание зачтено: вердикт correct."
    # Каждый шаг остался в трассе: читателю видно, что именно было сделано.
    assert [step.tool for step in outcome.trace] == ["write_code", "run_block", "check_exercise"]


async def test_declined_confirmation_is_not_a_success(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: Any,  # noqa: F811
) -> None:
    """Читатель отказал — агент обязан узнать об этом, а не отчитаться о правке."""
    llm = ScriptedLLM(
        [
            answer(PLAN),
            wants("write_code", {"block_id": "b1", "code": "SELECT 1"}),
            answer("Не стал заменять ваш код."),
        ],
    )
    ctx = lambda: context(session, conversation, llm=llm, client_tools=HANDS)  # noqa: E731

    await drain(run(conversation, "Впиши решение", ctx(), saver, exercise_page()))
    events = await drain(
        resume(conversation, CommandOutcome(ok=False, note="читатель не разрешил"), ctx(), saver),
    )

    outcome = events[-1].outcome
    assert outcome is not None
    assert outcome.trace[0].is_error is True
    assert "читатель не разрешил" in outcome.trace[0].label


async def test_notebook_cells_are_appended_one_by_one(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: Any,  # noqa: F811
) -> None:
    """Многошаговая задача идёт ячейками, а не одним куском."""
    page_with_notebook = page().model_copy(update={"active_block_id": "b2"})
    llm = ScriptedLLM(
        [
            answer(PLAN),
            wants("append_cell", {"block_id": "b2", "source": "import pandas as pd"}),
            wants("append_cell", {"block_id": "b2", "source": "df.head()"}),
            answer("Добавил две ячейки."),
        ],
    )
    ctx = lambda: context(session, conversation, llm=llm, client_tools=HANDS)  # noqa: E731

    await drain(run(conversation, "Собери ноутбук", ctx(), saver, page_with_notebook))
    ok = CommandOutcome(ok=True, note="Добавил ячейку кода.")
    await drain(resume(conversation, ok, ctx(), saver))
    events = await drain(resume(conversation, ok, ctx(), saver))

    outcome = events[-1].outcome
    assert outcome is not None
    assert [step.tool for step in outcome.trace] == ["append_cell", "append_cell"]


def test_notebook_block_is_reused_from_perception_tests() -> None:
    """Снимок ноутбука тот же, что и в наборе про восприятие."""
    assert notebook_block().kind == "notebook"
