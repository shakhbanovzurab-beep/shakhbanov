"""Инструменты осмотра, которые спрашивают ядро.

Форма датафрейма, строки на пробу, переменные и план запроса.

Служебный запуск идёт тем же сервисом и по тем же лимитам, что у читателя, но
ячейки не создаёт и вывода читателю не показывает. Агент называет имя, а не
код: имя проходит проверку схемой — это идентификатор, а не выражение."""

from typing import Any, ClassVar

from app.features.leo.commands import (
    MAX_SAMPLE_ROWS,
    DescribeDataFrameCommand,
    ExplainSqlCommand,
    LeoCommand,
    ListVariablesCommand,
    SampleRowsCommand,
)
from app.features.leo.i18n import Phrase
from app.features.leo.page import LabBlockSnapshot, PageContext
from app.features.leo.targets import BLOCK_FIELD, notebook, target
from app.features.leo.tools import ClientTool, ToolResult
from app.shared.enums import Locale

_NAME_FIELD: dict[str, Any] = {
    "type": "string",
    "description": Phrase(
        "Имя переменной или таблицы — идентификатор, а не выражение",
        "A variable or table name — an identifier, not an expression",
    ),
}
_BLOCK_ONLY: dict[str, Any] = {
    "type": "object",
    "properties": {"block_id": BLOCK_FIELD},
    "required": ["block_id"],
}


def _named(arguments: dict[str, Any], locale: Locale) -> str | ToolResult:
    """Имя, названное агентом, либо отказ: пустое имя смотреть негде."""
    name = str(arguments.get("name", "")).strip()
    if not name:
        return ToolResult(
            Phrase("Не сказано, что смотреть.", "You did not say what to look at.")(locale),
            Phrase("имя не названо", "no name given")(locale),
            [],
        )
    return name


def _executed(block: LabBlockSnapshot, locale: Locale) -> ToolResult | None:
    """Отказ, если ядро ещё ничего не считало.

    Спрашивать у ядра про переменную, которую в нём не создавали, — верный
    способ получить `NameError` и принять его за факт о данных. Написанная, но
    не выполненная ячейка переменной не создаёт.
    """
    if block.kind != "notebook" or any(cell.executed for cell in block.cells):
        return None
    text = Phrase(
        "В блоке «{title}» ещё ничего не выполнялось — ядро пустое, переменных в нём "
        "нет. Сначала запусти ячейки.",
        'Nothing has run in block "{title}" yet — the kernel is empty and holds no '
        "variables. Run the cells first.",
    )
    return ToolResult(
        text(locale, title=block.title or block.id),
        Phrase("в ядре пусто", "kernel is empty")(locale),
        [],
    )


class DescribeDataFrameTool(ClientTool):
    """Сводка по таблице, лежащей в переменной."""

    name = "describe_dataframe"
    running_label = Phrase("Смотрю таблицу…", "Looking at the table…")
    description = Phrase(
        "Показать форму и сводку таблицы: колонки, типы, число строк, пропуски. "
        "Спроси об этом ядро, прежде чем писать код по колонкам, которые "
        "помнишь: имена берутся из данных, а не из памяти. Считает служебно — "
        "ячейку в ноутбуке не создаёт.",
        "Show the shape and summary of a table: columns, types, row count, gaps. Ask the "
        "kernel before writing code against columns you remember: names come from the "
        "data, not from memory. Runs internally — creates no cell in the notebook.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"block_id": BLOCK_FIELD, "name": _NAME_FIELD},
        "required": ["block_id", "name"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает осмотр таблицы в переменной."""
        block = notebook(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block
        if (refusal := _executed(block, self.locale)) is not None:
            return refusal

        name = _named(arguments, self.locale)
        if isinstance(name, ToolResult):
            return name
        return DescribeDataFrameCommand(block_id=block.id, name=name)


class SampleRowsTool(ClientTool):
    """Первые строки таблицы или переменной."""

    name = "sample_rows"
    running_label = Phrase("Смотрю строки…", "Looking at the rows…")
    description = Phrase(
        "Показать первые строки: у ноутбука — из переменной в ядре, у задания "
        "на SQL — из таблицы набора данных. Взгляни на данные, прежде чем "
        "утверждать, что в них лежит: формат дат, регистр значений и пустоты "
        "видны только так. Считает служебно.",
        "Show the first rows: for a notebook from a kernel variable, for an SQL exercise "
        "from a dataset table. Look at the data before claiming what is in it: date "
        "formats, letter case and blanks are only visible this way. Runs internally.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "block_id": BLOCK_FIELD,
            "name": _NAME_FIELD,
            "limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": MAX_SAMPLE_ROWS,
                "description": Phrase("Сколько строк показать", "How many rows to show"),
            },
        },
        "required": ["block_id", "name"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает образец строк."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block
        # У SQL имя — это таблица набора данных, и её видно всегда. У ядра
        # имя — переменная, а переменные живут только там, где состояние
        # между запусками сохраняется: у ноутбука. Задание на Python считает
        # каждый раз заново, и смотреть в нём нечего.
        if block.language != "sql" and block.kind != "notebook":
            return self.refuse(
                Phrase(
                    "Блок «{title}» — это {kind} на {language}: он считает каждый запуск "
                    "заново, и переменных между запусками в нём не остаётся.",
                    'Block "{title}" is a {kind} in {language}: it computes every run from '
                    "scratch, and no variables survive between runs.",
                ),
                Phrase("у блока «{kind}» нет состояния", 'a "{kind}" block has no state'),
                title=block.title or block.id,
                kind=block.kind,
                language=block.language,
            )
        if (refusal := _executed(block, self.locale)) is not None:
            return refusal

        name = _named(arguments, self.locale)
        if isinstance(name, ToolResult):
            return name

        limit = int(arguments.get("limit", 10))
        if not 1 <= limit <= MAX_SAMPLE_ROWS:
            return self.refuse(
                Phrase("Строк можно посмотреть от 1 до {top}.", "You can look at 1 to {top} rows."),
                Phrase("столько строк не выйдет: {limit}", "that many rows will not work: {limit}"),
                top=MAX_SAMPLE_ROWS,
                limit=limit,
            )
        return SampleRowsCommand(block_id=block.id, name=name, limit=limit)


class ListVariablesTool(ClientTool):
    """Что живёт в ядре блока."""

    name = "list_kernel_variables"
    running_label = Phrase("Смотрю ядро…", "Looking at the kernel…")
    description = Phrase(
        "Перечислить переменные ядра с их типами и формой. Ядро держит "
        "состояние: переменная из выполненной ячейки существует, из написанной, "
        "но не запущенной — нет. Спроси об этом, прежде чем сослаться на "
        "переменную, которую видишь в тексте ячейки. Считает служебно.",
        "List the kernel's variables with their types and shapes. The kernel keeps state: "
        "a variable from an executed cell exists, one from a written but unrun cell does "
        "not. Ask before referring to a variable you see in a cell's text. Runs internally.",
    )
    parameters: ClassVar[dict[str, Any]] = _BLOCK_ONLY

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает перечень переменных ядра."""
        block = notebook(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block
        if (refusal := _executed(block, self.locale)) is not None:
            return refusal
        return ListVariablesCommand(block_id=block.id)


class ExplainSqlTool(ClientTool):
    """План запроса, лежащего в блоке."""

    name = "explain_sql"
    running_label = Phrase("Смотрю план запроса…", "Looking at the query plan…")
    description = Phrase(
        "Показать план выполнения запроса из блока. Нужен, когда запрос "
        "верный, но считает долго: план говорит, где идёт полный проход по "
        "таблице. Запрос берётся из блока — свой сюда не подставить.",
        "Show the execution plan of the block's query. Needed when the query is right but "
        "slow: the plan shows where a full table scan happens. The query is taken from the "
        "block — you cannot pass your own.",
    )
    parameters: ClassVar[dict[str, Any]] = _BLOCK_ONLY

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает разбор плана."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block
        if block.language != "sql":
            return self.refuse(
                Phrase(
                    "Блок «{title}» — на {language}, плана запроса у него нет.",
                    'Block "{title}" is in {language}; it has no query plan.',
                ),
                Phrase("{language}", "{language}"),
                title=block.title or block.id,
                language=block.language,
            )
        if not block.code.strip():
            return self.refuse(
                Phrase("В блоке нет запроса.", "The block has no query."),
                Phrase("запроса нет", "no query"),
            )
        return ExplainSqlCommand(block_id=block.id)
