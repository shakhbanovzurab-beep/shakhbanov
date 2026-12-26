"""Инструменты осмотра результата: чем агент смотрит, а не догадывается.

Со снимком страницы приезжает дайджест запуска — статус, форма таблицы, первые
строки, класс ошибки. Этого хватает, чтобы решить следующий шаг, и не хватает,
чтобы понять данные: сколько строк на самом деле, что лежит в переменной, чем
кончился traceback ниже первой строки. Всё это осталось в браузере, и группа D
каталога забирает его оттуда.

Часть инструментов ничего не исполняет: полный вывод уже лежит в блоке, его
надо только прочитать. Часть спрашивает ядро — узнать, что в переменной, можно
только у того, кто её держит. Такой запуск служебный: он идёт тем же сервисом
и по тем же лимитам, что у читателя (§10 — отдельного пути исполнения для
агента нет), но ячейки не создаёт и вывода читателю не показывает.

Произвольный код инструменты не принимают (§5). Агент называет имя переменной
или таблицы, а служебный код по нему складывает браузер: язык блока знает он.
Имя проходит проверку схемой — это идентификатор, а не выражение, — и поэтому
подстановка безопасна по построению, а не по внимательности.

Смотреть полагается до того, как писать. «Запрос верный» без запуска запрещено
(§6), а «в `df` наверняка есть колонка `date`» без осмотра — то же самое
утверждение, только про данные.
"""

from typing import Any, ClassVar

from app.features.leo.commands import (
    CompareResultCommand,
    LeoCommand,
    ReadOutputsCommand,
)
from app.features.leo.i18n import Phrase
from app.features.leo.page import PageContext
from app.features.leo.probes import (
    DescribeDataFrameTool,
    ExplainSqlTool,
    ListVariablesTool,
    SampleRowsTool,
)
from app.features.leo.targets import BLOCK_FIELD, cell_absent, target
from app.features.leo.tools import ClientTool, ToolResult
from app.shared.enums import Locale

_ONE_CELL: dict[str, Any] = {
    "type": "string",
    "description": Phrase(
        "Ячейка ноутбука, если нужна одна", "A notebook cell, if only one is needed"
    ),
}
NEVER_RUN_STEP = Phrase("блок ещё не запускали", "block has not been run yet")


class ReadOutputsTool(ClientTool):
    """Полный вывод блока или ячейки."""

    name = "read_outputs"
    running_label = Phrase("Смотрю вывод…", "Reading the output…")
    description = Phrase(
        "Прочитать полный вывод блока или ячейки: таблицу целиком, всю печать, "
        "traceback до последней строки. Со страницей приезжает только дайджест — "
        "бери этот инструмент, когда решение зависит от самих данных, а не от "
        "того, получилось или упало. Ничего не исполняет.",
        "Read the full output of a block or cell: the whole table, all printed output, the "
        "traceback down to the last line. The page brings only a digest — use this tool "
        "when the decision depends on the data itself, not on whether it worked or failed. "
        "Executes nothing.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"block_id": BLOCK_FIELD, "cell_id": _ONE_CELL},
        "required": ["block_id"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает чтение вывода."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block

        cell_id = str(arguments.get("cell_id", "")).strip() or None
        if cell_id is not None and (refusal := cell_absent(block, cell_id, self.locale)):
            return refusal
        if block.last_result is None and cell_id is None:
            return self.refuse(
                Phrase(
                    "Блок «{title}» ещё не запускали — вывода у него нет.",
                    'Block "{title}" has not been run yet — it has no output.',
                ),
                NEVER_RUN_STEP,
                title=block.title or block.id,
            )
        return ReadOutputsCommand(block_id=block.id, cell_id=cell_id)


class ReadTracebackTool(ClientTool):
    """Разбор упавшего запуска."""

    name = "read_traceback"
    running_label = Phrase("Читаю traceback…", "Reading the traceback…")
    description = Phrase(
        "Прочитать traceback упавшего запуска целиком. Дайджест везёт только "
        "класс ошибки и её строку, а место падения — строка кода и цепочка "
        "вызовов — остаётся здесь. Чинить по классу ошибки, не посмотрев, где "
        "она произошла, — значит править наугад.",
        "Read the full traceback of a failed run. The digest carries only the error class "
        "and its line, while the place it broke — the line of code and the call chain — "
        "stays here. Fixing by the error class without looking where it happened is "
        "guesswork.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"block_id": BLOCK_FIELD, "cell_id": _ONE_CELL},
        "required": ["block_id"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает чтение traceback: та же команда, другой разбор квитанции."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block

        cell_id = str(arguments.get("cell_id", "")).strip() or None
        if cell_id is not None and (refusal := cell_absent(block, cell_id, self.locale)):
            return refusal
        # Отказ по снимку: если последний запуск прошёл, traceback читать
        # нечего. Ячейку не проверяем — её собственный результат в дайджест
        # блока не попадает.
        if cell_id is None and block.last_result is not None and block.last_result.error is None:
            return self.refuse(
                Phrase(
                    "Последний запуск блока «{title}» прошёл без ошибки.",
                    'The last run of block "{title}" finished without an error.',
                ),
                Phrase("ошибки не было", "there was no error"),
                title=block.title or block.id,
            )
        return ReadOutputsCommand(block_id=block.id, cell_id=cell_id)


class CompareResultTool(ClientTool):
    """Сверка вышедшего с ожидаемым."""

    name = "compare_result"
    running_label = Phrase("Сверяю результат…", "Comparing the result…")
    description = Phrase(
        "Сверить настоящий результат блока с тем, чего ты ждал: колонки и число "
        "строк. Отвечает про то, что вышло на самом деле, — расхождение придёт "
        "как есть. Это отладка, а не зачёт: решение засчитывает только "
        "check_exercise, и подгонять под него ничего нельзя.",
        "Compare the block's actual result with what you expected: columns and row count. "
        "It reports what really came out — a mismatch arrives as is. This is debugging, "
        "not a pass: only check_exercise accepts a solution, and nothing may be fitted to it.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "block_id": BLOCK_FIELD,
            "columns": {
                "type": "array",
                "items": {"type": "string"},
                "description": Phrase("Колонки, которых ты ждёшь", "The columns you expect"),
            },
            "row_count": {
                "type": "integer",
                "minimum": 0,
                "description": Phrase("Сколько ждёшь строк", "How many rows you expect"),
            },
        },
        "required": ["block_id"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает сверку."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block
        if block.last_result is None:
            return self.refuse(
                Phrase(
                    "Блок «{title}» ещё не запускали — сверять не с чем.",
                    'Block "{title}" has not been run yet — there is nothing to compare.',
                ),
                NEVER_RUN_STEP,
                title=block.title or block.id,
            )

        raw = arguments.get("columns")
        columns = [str(item) for item in raw] if isinstance(raw, list) else []
        count = arguments.get("row_count")
        if not columns and count is None:
            return self.refuse(
                Phrase(
                    "Не сказано, чего ты ждёшь: назови колонки или число строк.",
                    "You did not say what you expect: name the columns or the row count.",
                ),
                Phrase("не с чем сверять", "nothing to compare with"),
            )
        return CompareResultCommand(
            block_id=block.id,
            columns=columns,
            row_count=None if count is None else int(count),
        )


def build_inspection_tools(locale: Locale) -> dict[str, ClientTool]:
    """Инструменты осмотра результата — группа D каталога."""
    tools: list[ClientTool] = [
        ReadOutputsTool(locale),
        ReadTracebackTool(locale),
        DescribeDataFrameTool(locale),
        SampleRowsTool(locale),
        ListVariablesTool(locale),
        ExplainSqlTool(locale),
        CompareResultTool(locale),
    ]
    return {tool.name: tool for tool in tools}
