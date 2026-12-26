"""Восприятие страницы и канал команд интерфейсу.

Проверяется три вещи. Что агент видит открытые блоки и рассказывает о них по
снимку, а не по памяти. Что команду браузеру он отдаёт через прерывание графа и
не считает выполненной без квитанции. И что отказать он умеет здесь же, не
беспокоя ту сторону: несуществующего блока на странице нет и без похода в неё.
"""

from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.lab.schemas import LabExerciseBrief
from app.features.leo.commands import (
    AppendCellCommand,
    CheckExerciseCommand,
    CommandOutcome,
    FocusBlockCommand,
    NavigateCommand,
    OpenArticleCommand,
    RunBlockCommand,
    WriteCodeCommand,
)
from app.features.leo.data_tools import build_data_tools
from app.features.leo.graph.nodes.act import act
from app.features.leo.graph.nodes.delegate import delegate
from app.features.leo.graph.nodes.execute import execute
from app.features.leo.graph.state import LeoState, ToolRequest
from app.features.leo.models import Conversation
from app.features.leo.navigation import build_client_tools
from app.features.leo.page import BlockResult, LabBlockSnapshot, LabCellView, PageContext
from app.features.leo.perception import build_page_tools
from app.features.leo.tools import ToolResult
from app.shared.enums import Locale
from tests.leo_harness import context, conversation, runtime, texts  # noqa: F401

PAGE_TOOLS = build_page_tools(Locale.RU)
CLIENT_TOOLS = build_client_tools(Locale.RU)
DATA_TOOLS = build_data_tools(Locale.RU)


def exercise_block() -> LabBlockSnapshot:
    """Задание на SQL, уже запущенное с ошибкой."""
    return LabBlockSnapshot(
        id="b1",
        kind="exercise",
        title="Топ фильмов по прокату",
        language="sql",
        dataset_id="dvdrental",
        exercise=LabExerciseBrief(
            id="sql-top",
            title="Топ фильмов",
            statement="Выведите пять фильмов с наибольшей выручкой.",
            requirements=["ORDER BY по убыванию", "ровно пять строк"],
        ),
        code="SELECT * FROM film",
        phase="failed",
        last_result=BlockResult(
            status="error",
            columns=[],
            row_count=0,
            preview="",
            error="UndefinedTable: relation «flim» does not exist",
        ),
    )


def notebook_block() -> LabBlockSnapshot:
    """Ноутбук с двумя ячейками и удачным запуском."""
    return LabBlockSnapshot(
        id="b2",
        kind="notebook",
        title="Разбор витрины",
        language="python",
        code="import pandas as pd",
        cells=[
            LabCellView(id="c1", kind="code", source="import pandas as pd"),
            LabCellView(id="c2", kind="text", source="Считаем среднее"),
        ],
        last_result=BlockResult(
            status="success",
            columns=["month", "revenue"],
            row_count=12,
            preview="готово\n",
        ),
    )


def page() -> PageContext:
    """Страница статьи с двумя блоками; текущий — ноутбук."""
    return PageContext(
        route="/blog/window-functions",
        article_slug="window-functions",
        article_title="Оконные функции",
        blocks=[exercise_block(), notebook_block()],
        active_block_id="b2",
    )


# --- Чтение страницы -----------------------------------------------------


def test_page_context_names_route_article_and_blocks() -> None:
    result = PAGE_TOOLS["get_page_context"].read(page(), {})

    assert "/blog/window-functions" in result.content
    assert "Оконные функции" in result.content
    assert "[b1]" in result.content
    assert "[b2]" in result.content
    assert "← текущий" in result.content


def test_page_context_admits_it_sees_nothing() -> None:
    """Без снимка агент обязан сказать об этом, а не выдумать страницу."""
    result = PAGE_TOOLS["get_page_context"].read(None, {})

    assert "не приехал" in result.content


def test_page_context_reports_selection() -> None:
    snapshot = page().model_copy(update={"selection": "оконная функция"})

    result = PAGE_TOOLS["get_page_context"].read(snapshot, {})

    assert "оконная функция" in result.content


def test_list_blocks_marks_the_current_one() -> None:
    result = PAGE_TOOLS["list_blocks"].read(page(), {})

    assert result.summary == "2 блока"
    assert "← текущий" in result.content.split("\n")[1]


def test_list_blocks_names_the_exercises() -> None:
    """Список отвечает на главный вопрос: где на странице задания.

    Без этого агент открывал блоки по одному, чтобы выяснить, есть ли в них
    задание, и на практикуме из четырёх заданий среди десяти блоков тратил на
    разведку весь запас ходов.
    """
    result = PAGE_TOOLS["list_blocks"].read(page(), {})

    assert "— задание «Топ фильмов»" in result.content
    # У блока без задания приписки нет: список не должен обещать того, чего в
    # блоке не лежит.
    assert result.content.split("\n")[1].count("задание «") == 0


def test_list_blocks_on_empty_page() -> None:
    result = PAGE_TOOLS["list_blocks"].read(PageContext(), {})

    assert "интерактивных блоков нет" in result.content


def test_get_block_shows_code_cells_and_failure() -> None:
    result = PAGE_TOOLS["get_block"].read(page(), {"block_id": "b1"})

    assert "SELECT * FROM film" in result.content
    assert "UndefinedTable" in result.content
    assert "Топ фильмов" in result.content


def test_get_block_lists_cells_of_a_notebook() -> None:
    result = PAGE_TOOLS["get_block"].read(page(), {"block_id": "b2"})

    assert "[c1] code" in result.content
    assert "[c2] text" in result.content
    assert "колонки month, revenue" in result.content


def test_get_block_falls_back_to_the_current_one() -> None:
    """Без указания блока разговор идёт о том, с которым читатель работал."""
    result = PAGE_TOOLS["get_block"].read(page(), {})

    assert "Разбор витрины" in result.content


def test_get_block_says_which_blocks_exist() -> None:
    result = PAGE_TOOLS["get_block"].read(page(), {"block_id": "нет-такого"})

    assert "Есть: b1, b2" in result.content


def test_get_exercise_returns_statement_and_requirements() -> None:
    result = PAGE_TOOLS["get_exercise"].read(page(), {"block_id": "b1"})

    assert "наибольшей выручкой" in result.content
    assert "— ровно пять строк" in result.content


def test_get_exercise_admits_a_free_block_has_none() -> None:
    result = PAGE_TOOLS["get_exercise"].read(page(), {"block_id": "b2"})

    assert "свободная среда" in result.content


# --- Данные --------------------------------------------------------------


async def test_list_datasets_names_the_catalogue(session: AsyncSession) -> None:
    result = await DATA_TOOLS["list_datasets"].run(session, {})

    assert "dvdrental" in result.content


async def test_list_datasets_narrows_to_a_course(session: AsyncSession) -> None:
    result = await DATA_TOOLS["list_datasets"].run(session, {"course": "pyspark"})

    assert "dvdrental" not in result.content


async def test_dataset_schema_needs_a_name(session: AsyncSession) -> None:
    result = await DATA_TOOLS["get_dataset_schema"].run(session, {"dataset_id": " "})

    assert "Не назван набор данных" in result.content


# --- Команды браузеру ----------------------------------------------------


def test_navigate_builds_a_route() -> None:
    built = CLIENT_TOOLS["navigate"].build(None, {"route": "/lab"})

    assert isinstance(built, NavigateCommand)
    assert built.route == "/lab"


@pytest.mark.parametrize("route", ["https://example.com", "javascript:alert(1)", "lab", ""])
def test_navigate_refuses_anything_but_a_site_route(route: str) -> None:
    """Адрес приходит от модели. Уводить читателя с сайта агент не вправе."""
    built = CLIENT_TOOLS["navigate"].build(None, {"route": route})

    assert isinstance(built, ToolResult)
    assert "не маршрут этого сайта" in built.content


def test_open_article_builds_a_slug() -> None:
    built = CLIENT_TOOLS["open_article"].build(None, {"slug": "stl"})

    assert isinstance(built, OpenArticleCommand)
    assert built.slug == "stl"


def test_focus_block_builds_a_command_for_a_block_on_the_page() -> None:
    built = CLIENT_TOOLS["focus_block"].build(page(), {"block_id": "b1"})

    assert isinstance(built, FocusBlockCommand)


def test_focus_block_refuses_without_bothering_the_browser() -> None:
    """Снимок страницы уже здесь: спрашивать браузер о том, чего в нём нет, незачем."""
    built = CLIENT_TOOLS["focus_block"].build(page(), {"block_id": "нет-такого"})

    assert isinstance(built, ToolResult)
    assert "Есть: b1, b2" in built.content


# --- Узлы ----------------------------------------------------------------


async def test_execute_reads_the_page_snapshot(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Инструмент страницы отвечает по снимку и в базу не ходит."""
    state = LeoState(
        page=page(),
        pending=[ToolRequest(call_id="1", name="list_blocks")],
    )

    update = await execute(
        state,
        runtime(context(session, conversation, page_tools=PAGE_TOOLS)),
    )

    assert "[b1]" in update["messages"][-1]["content"]
    assert update["trace"][0].tool == "list_blocks"


async def test_act_sends_a_browser_command_to_delegate(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    events: list[Any] = []
    state = LeoState(steps=1, pending=[ToolRequest(call_id="1", name="navigate")])

    command = await act(
        state,
        runtime(context(session, conversation, client_tools=CLIENT_TOOLS), events),
    )

    assert command.goto == "delegate"
    assert texts(events, "step") == ["Перехожу…"]


async def test_act_prefers_the_browser_command_over_server_calls(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Смешивать их в одном шаге нельзя: узел с прерыванием выполняется заново."""
    state = LeoState(
        steps=1,
        pending=[
            ToolRequest(call_id="1", name="list_blocks"),
            ToolRequest(call_id="2", name="navigate"),
        ],
    )

    command = await act(
        state,
        runtime(
            context(session, conversation, page_tools=PAGE_TOOLS, client_tools=CLIENT_TOOLS),
        ),
    )

    assert command.goto == "delegate"


async def test_delegate_refuses_without_stopping_the_graph(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Отказ, для которого браузер не нужен, не доходит до прерывания."""
    state = LeoState(
        page=page(),
        pending=[ToolRequest(call_id="1", name="focus_block", arguments={"block_id": "нет"})],
    )

    command = await delegate(
        state,
        runtime(context(session, conversation, client_tools=CLIENT_TOOLS)),
    )

    assert command.update is not None
    assert command.update["pending"] == []
    assert command.update["trace"][0].is_error is True
    assert "Есть: b1, b2" in command.update["messages"][-1]["content"]
    # Очередь пуста — идём разбирать результат, а не отвечать: модель ещё не
    # видела, чем кончилась команда.
    assert command.goto == "inspect"


async def test_delegate_ignores_an_empty_queue(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    command = await delegate(
        LeoState(),
        runtime(context(session, conversation, client_tools=CLIENT_TOOLS)),
    )

    assert command.goto == "inspect"
    assert command.update is None


def test_receipt_shapes_match_the_contract() -> None:
    """Формы команд и квитанции — то, что разбирают типы фронтенда."""
    assert NavigateCommand(route="/lab").model_dump() == {"type": "navigate", "route": "/lab"}
    assert OpenArticleCommand(slug="stl").model_dump() == {"type": "open_article", "slug": "stl"}
    assert FocusBlockCommand(block_id="b1").model_dump() == {
        "type": "focus_block",
        "block_id": "b1",
    }
    # `code` — код блока после правки: его знает только та сторона, которая
    # правила, строки склеивает браузер. `block` — свежий снимок блока после
    # команды: без него агент работал бы по картине, снятой в начале хода.
    assert CommandOutcome(ok=True, note="перешёл").model_dump() == {
        "ok": True,
        "note": "перешёл",
        "code": None,
        "block": None,
    }


def test_hand_command_shapes_match_the_contract() -> None:
    """Формы команд рук — то, что разбирают типы фронтенда."""
    assert WriteCodeCommand(block_id="b1", code="SELECT 1").model_dump() == {
        "type": "write_code",
        "block_id": "b1",
        "code": "SELECT 1",
        "cell_id": None,
    }
    assert RunBlockCommand(block_id="b1").model_dump() == {
        "type": "run_block",
        "block_id": "b1",
        "cell_id": None,
    }
    assert CheckExerciseCommand(block_id="b1").model_dump() == {
        "type": "check_exercise",
        "block_id": "b1",
    }
    assert AppendCellCommand(block_id="b2").model_dump() == {
        "type": "append_cell",
        "block_id": "b2",
        "kind": "code",
        "source": "",
    }
