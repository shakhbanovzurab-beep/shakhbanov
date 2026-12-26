"""Осмотр результата: агент смотрит, а не догадывается.

Здесь проверяется то, ради чего группа D вообще нужна: до браузера доезжает
ровно то, что агент вправе спросить, а всё, чего в снимке страницы нет,
отсекается здесь же — гонять команду через прерывание ради ответа «такого
блока нет» незачем.

Отдельно сторожатся два запрета постановки: инструменты не принимают
произвольный код (§5), и служебный запуск не превращается в отдельный путь
исполнения (§10) — команда несёт имя, а код по нему складывает браузер.
"""

import pytest
from pydantic import ValidationError

from app.features.leo.commands import (
    CompareResultCommand,
    DescribeDataFrameCommand,
    ExplainSqlCommand,
    ListVariablesCommand,
    ReadOutputsCommand,
    SampleRowsCommand,
)
from app.features.leo.inspection import build_inspection_tools
from app.features.leo.page import BlockResult, LabBlockSnapshot, LabCellView, PageContext
from app.features.leo.tools import ToolResult
from app.shared.enums import Locale

TOOLS = build_inspection_tools(Locale.RU)


def notebook(*, executed: bool = True, result: BlockResult | None = None) -> LabBlockSnapshot:
    """Ноутбук с одной ячейкой — выполненной или ещё нет."""
    return LabBlockSnapshot(
        id="nb",
        kind="notebook",
        title="Ноутбук",
        language="python",
        code="df = load()",
        cells=[LabCellView(id="c1", kind="code", source="df = load()", executed=executed)],
        last_result=result,
    )


def exercise(language: str = "sql", code: str = "SELECT 1") -> LabBlockSnapshot:
    """Задание: блок без ячеек и без ядра с состоянием."""
    return LabBlockSnapshot(
        id="ex",
        kind="exercise",
        title="Задание",
        language=language,  # type: ignore[arg-type]
        code=code,
        last_result=BlockResult(status="success", columns=["name"], row_count=3),
    )


def page(*blocks: LabBlockSnapshot) -> PageContext:
    """Страница с этими блоками; первый — текущий."""
    return PageContext(
        route="/lab",
        blocks=list(blocks),
        active_block_id=blocks[0].id if blocks else None,
    )


def build(tool: str, page_context: PageContext | None, **arguments: object) -> object:
    """Собирает команду инструментом осмотра.

    Первый параметр назван `tool`, а не `name`: `name` — это имя переменной,
    которое инструменты осмотра принимают аргументом, и совпадение имён
    развело бы вызовы теста и инструмента.
    """
    return TOOLS[tool].build(page_context, dict(arguments))


# --- Каталог ---


def test_the_catalogue_covers_group_d() -> None:
    """Все семь инструментов §5.D на месте и зовутся именами из постановки."""
    assert set(TOOLS) == {
        "read_outputs",
        "read_traceback",
        "describe_dataframe",
        "sample_rows",
        "list_kernel_variables",
        "explain_sql",
        "compare_result",
    }


def test_no_tool_accepts_code() -> None:
    """Ни один инструмент осмотра не принимает код.

    §5: «ни один инструмент не принимает произвольный SQL/шелл в обход
    песочницы». Служебный код складывает браузер, а модель называет имя.
    """
    for tool in TOOLS.values():
        fields = set(type(tool).parameters["properties"])
        assert not fields & {"code", "source", "sql", "query", "expression"}


# --- Чтение вывода ---


def test_read_outputs_reaches_the_browser() -> None:
    """Полный вывод берётся у той стороны, где он остался."""
    command = build("read_outputs", page(notebook(result=BlockResult(status="success"))))

    assert isinstance(command, ReadOutputsCommand)
    assert command.block_id == "nb"


def test_reading_a_block_that_never_ran_is_refused_here() -> None:
    """Незапускавшийся блок отсекается по снимку, не беспокоя браузер."""
    command = build("read_outputs", page(notebook(result=None)))

    assert isinstance(command, ToolResult)
    assert "не запускали" in command.summary


def test_a_traceback_is_not_read_from_a_successful_run() -> None:
    """Разбирать падение там, где его не было, незачем."""
    command = build("read_traceback", page(notebook(result=BlockResult(status="success"))))

    assert isinstance(command, ToolResult)
    assert "ошибки не было" in command.summary


def test_a_traceback_is_read_after_a_failure() -> None:
    """А после падения — читается целиком."""
    failed = BlockResult(status="error", error="NameError: name 'df' is not defined")
    command = build("read_traceback", page(notebook(result=failed)))

    assert isinstance(command, ReadOutputsCommand)


# --- Ядро ---


def test_an_empty_kernel_is_not_questioned() -> None:
    """У ядра, в котором ничего не выполняли, переменных не спрашивают.

    Написанная, но не запущенная ячейка переменной не создаёт: спросить о ней
    значило бы получить `NameError` и принять его за факт о данных.
    """
    command = build("describe_dataframe", page(notebook(executed=False)), name="df")

    assert isinstance(command, ToolResult)
    assert "в ядре пусто" in command.summary


def test_a_variable_is_inspected_by_name() -> None:
    """Команда несёт имя, а не выражение."""
    command = build("describe_dataframe", page(notebook()), name="df")

    assert isinstance(command, DescribeDataFrameCommand)
    assert command.name == "df"


def test_an_expression_is_not_a_name() -> None:
    """Схема не пропустит выражение под видом имени."""
    with pytest.raises(ValidationError):
        DescribeDataFrameCommand(block_id="nb", name="df.drop(columns=['x'])")


def test_variables_are_listed_for_a_notebook() -> None:
    """Перечень переменных спрашивается у ядра ноутбука."""
    command = build("list_kernel_variables", page(notebook()))

    assert isinstance(command, ListVariablesCommand)


def test_an_exercise_has_no_kernel_to_list() -> None:
    """У задания ядра с состоянием нет, и перечня переменных тоже."""
    command = build("list_kernel_variables", page(exercise()))

    assert isinstance(command, ToolResult)
    assert "не ноутбук" in command.summary


# --- Строки ---


def test_rows_are_sampled_from_a_sql_table() -> None:
    """У SQL имя — это таблица набора данных, и её видно всегда."""
    command = build("sample_rows", page(exercise()), name="film", limit=5)

    assert isinstance(command, SampleRowsCommand)
    assert (command.name, command.limit) == ("film", 5)


def test_rows_are_not_sampled_where_nothing_survives_between_runs() -> None:
    """Задание на Python считает заново — переменных в нём не остаётся."""
    command = build("sample_rows", page(exercise("python")), name="df")

    assert isinstance(command, ToolResult)
    assert "нет состояния" in command.summary


def test_a_sample_beyond_the_limit_is_refused() -> None:
    """Пересказ таблицы в переписку — не осмотр."""
    command = build("sample_rows", page(exercise()), name="film", limit=5000)

    assert isinstance(command, ToolResult)
    assert "столько строк не выйдет" in command.summary


# --- План запроса ---


def test_a_plan_is_read_for_sql() -> None:
    """План берётся у запроса, который лежит в блоке."""
    command = build("explain_sql", page(exercise()))

    assert isinstance(command, ExplainSqlCommand)


def test_a_python_block_has_no_query_plan() -> None:
    """У Python-блока плана запроса нет."""
    command = build("explain_sql", page(exercise("python", code="print(1)")))

    assert isinstance(command, ToolResult)
    assert "python" in command.summary


# --- Сверка ---


def test_a_comparison_needs_an_expectation() -> None:
    """Сверять «ни с чем» нельзя: это был бы вопрос без вопроса."""
    command = build("compare_result", page(exercise()))

    assert isinstance(command, ToolResult)
    assert "не с чем сверять" in command.summary


def test_a_comparison_carries_the_expectation_to_the_browser() -> None:
    """Ожидание едет на ту сторону, где лежит настоящий результат."""
    command = build("compare_result", page(exercise()), columns=["name"], row_count=3)

    assert isinstance(command, CompareResultCommand)
    assert (command.columns, command.row_count) == (["name"], 3)


def test_a_comparison_without_a_run_is_refused() -> None:
    """Сверять не с чем, пока блок не запускали."""
    command = build("compare_result", page(notebook(result=None)), row_count=3)

    assert isinstance(command, ToolResult)
    assert "не запускали" in command.summary


# --- Отсутствующая страница ---


def test_without_a_page_inspection_refuses_locally() -> None:
    """Без снимка страницы осматривать нечего, и браузер об этом не тревожат."""
    for tool in TOOLS:
        command = build(tool, None, name="df", columns=["a"])
        assert isinstance(command, ToolResult), tool
        assert "страницу не видно" in command.summary, tool


# --- Контракт с фронтендом ---


def test_inspection_command_shapes_match_the_contract() -> None:
    """Формы команд осмотра — то, что разбирают типы фронтенда.

    Расхождение проявится не в CI, а у читателя: команда доедет до браузера и
    там не разберётся. Поэтому формы сверяются полем в поле.
    """
    assert ReadOutputsCommand(block_id="b1").model_dump() == {
        "type": "read_outputs",
        "block_id": "b1",
        "cell_id": None,
    }
    assert DescribeDataFrameCommand(block_id="b1", name="df").model_dump() == {
        "type": "describe_dataframe",
        "block_id": "b1",
        "name": "df",
    }
    assert SampleRowsCommand(block_id="b1", name="film").model_dump() == {
        "type": "sample_rows",
        "block_id": "b1",
        "name": "film",
        "limit": 10,
    }
    assert ListVariablesCommand(block_id="b1").model_dump() == {
        "type": "list_kernel_variables",
        "block_id": "b1",
    }
    assert ExplainSqlCommand(block_id="b1").model_dump() == {
        "type": "explain_sql",
        "block_id": "b1",
    }
    assert CompareResultCommand(block_id="b1", columns=["name"]).model_dump() == {
        "type": "compare_result",
        "block_id": "b1",
        "columns": ["name"],
        "row_count": None,
    }
