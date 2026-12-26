"""Инструменты, которыми агент работает руками: код, ячейки, запуск, проверка.

Главный принцип постановки: если действие можно выполнить в интерфейсе, агент
выполняет его там, а не рассказывает читателю, как это сделать. «Вот запрос,
вставьте его и нажмите Выполнить» — это дефект поведения, а не ответ.

Исполняет их браузер, поэтому каждый инструмент — `ClientTool`: он собирает
команду, граф останавливается на прерывании и ждёт квитанции. Отказать
инструмент умеет и здесь, не беспокоя ту сторону: чего нет в снимке страницы,
того нет и в браузере.

Подтверждения (§9) спрашивает интерфейс. Живое состояние блока есть только у
него, а граф в этот момент стоит и ждёт ответа; отказ читателя приезжает
обычной квитанцией. Список того, что требует подтверждения, повторён в
описаниях инструментов — модель должна знать, что перезапись чужой работы
бесплатной не бывает.

Здесь — правка кода. Ячейки живут в `cells.py`, запуск и среда — в `runs.py`;
набор рук собирается здесь целиком.
"""

from typing import Any, ClassVar

from app.features.lab.limits import MAX_CODE_CHARS
from app.features.leo.cells import (
    AppendCellTool,
    DeleteCellTool,
    InsertCellTool,
    MoveCellTool,
    SetCellKindTool,
)
from app.features.leo.commands import (
    EditCellRangeCommand,
    LeoCommand,
    ResetBlockCommand,
    RestorePreviousCodeCommand,
    WriteCodeCommand,
)
from app.features.leo.i18n import Phrase
from app.features.leo.page import LabBlockSnapshot, PageContext
from app.features.leo.runs import (
    CheckExerciseTool,
    InstallPackagesTool,
    RestartKernelTool,
    RunAllTool,
    RunBlockTool,
    StopExecutionTool,
)
from app.features.leo.targets import BLOCK_FIELD, cell_absent, target
from app.features.leo.tools import ClientTool, ToolResult
from app.shared.enums import Locale

CELL_FIELD: dict[str, Any] = {
    "type": "string",
    "description": Phrase(
        "Ячейка ноутбука, если нужна конкретная",
        "A notebook cell, if a specific one is needed",
    ),
}


def _source_of(block: LabBlockSnapshot, cell_id: str | None) -> str | None:
    """Текст, к которому относится правка: ячейка или код блока целиком."""
    if cell_id is None:
        return block.code or None
    found = next((cell for cell in block.cells if cell.id == cell_id), None)
    return found.source if found is not None else None


class WriteCodeTool(ClientTool):
    """Запись кода в блок страницы."""

    name = "write_code"
    running_label = Phrase("Пишу код…", "Writing code…")
    description = Phrase(
        "Вписать код в блок страницы. Без указания ячейки код идёт в последнюю "
        "кодовую. Это правка работы читателя: если в блоке уже есть его код, "
        "интерфейс спросит подтверждения, и читатель вправе отказать. "
        "Пиши целое решение, а не обрывок: блок исполняется как есть. "
        "Комментарии в коде — по-русски.",
        "Write code into a block on the page. Without a cell the code goes into the "
        "last code cell. This edits the reader's work: if the block already holds their "
        "code, the interface asks for confirmation and the reader may refuse. Write a "
        "whole solution, not a fragment: the block runs as is. Code comments in English.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "block_id": BLOCK_FIELD,
            "code": {"type": "string", "description": Phrase("Код целиком", "The whole code")},
            "cell_id": CELL_FIELD,
        },
        "required": ["block_id", "code"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает запись кода."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block

        code = str(arguments.get("code", ""))
        if not code.strip():
            return self.refuse(
                Phrase("Пустой код писать незачем.", "There is no point writing empty code."),
                Phrase("пустой код", "empty code"),
            )
        if len(code) > MAX_CODE_CHARS:
            return self.refuse(
                Phrase(
                    "Код длиннее {limit} символов — столько среда не примет.",
                    "The code is longer than {limit} characters — the lab will not accept it.",
                ),
                Phrase("код слишком длинный", "code too long"),
                limit=MAX_CODE_CHARS,
            )

        cell_id = str(arguments.get("cell_id", "")).strip() or None
        if cell_id is not None and (refusal := cell_absent(block, cell_id, self.locale)):
            return refusal
        return WriteCodeCommand(block_id=block.id, code=code, cell_id=cell_id)


class EditCellRangeTool(ClientTool):
    """Точечная правка строк внутри ячейки."""

    name = "edit_cell_range"
    running_label = Phrase("Правлю строки…", "Editing lines…")
    description = Phrase(
        "Заменить строки внутри ячейки, не переписывая её целиком. Строки "
        "нумеруются с единицы, обе границы включительно. Пользуйся этим, когда "
        "просят поменять одно место: «окно на семь дней», «другой порог». "
        "Переписывать ячейку целиком ради одной строки — значит терять всё "
        "остальное, что читатель в ней написал.",
        "Replace lines inside a cell without rewriting it whole. Lines are numbered from "
        'one, both bounds inclusive. Use it when one place has to change: "a seven-day '
        'window", "a different threshold". Rewriting a whole cell for one line loses '
        "everything else the reader wrote in it.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "block_id": BLOCK_FIELD,
            "cell_id": {
                "type": "string",
                "description": Phrase("Ячейка ноутбука", "Notebook cell"),
            },
            "first_line": {"type": "integer", "minimum": 1},
            "last_line": {"type": "integer", "minimum": 1},
            "replacement": {
                "type": "string",
                "description": Phrase(
                    "Чем заменить эти строки", "What to replace these lines with"
                ),
            },
        },
        "required": ["block_id", "first_line", "last_line", "replacement"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает точечную правку."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block

        cell_id = str(arguments.get("cell_id", "")).strip() or None
        if cell_id is not None and (refusal := cell_absent(block, cell_id, self.locale)):
            return refusal

        first, last = int(arguments.get("first_line", 1)), int(arguments.get("last_line", 1))
        if last < first:
            return self.refuse(
                Phrase(
                    "Строка {last} идёт раньше строки {first} — такого промежутка нет.",
                    "Line {last} comes before line {first} — there is no such range.",
                ),
                Phrase("промежуток строк наизнанку", "line range inside out"),
                first=first,
                last=last,
            )

        source = _source_of(block, cell_id)
        if source is None:
            return self.refuse(
                Phrase(
                    "В блоке нечего править: он пуст.",
                    "There is nothing to edit: the block is empty.",
                ),
                Phrase("в блоке пусто", "block is empty"),
            )

        total = len(source.splitlines())
        if first > total:
            return self.refuse(
                Phrase(
                    "В ячейке {total} строк, а правка начинается со строки {first}.",
                    "The cell has {total} lines, and the edit starts at line {first}.",
                ),
                Phrase("такой строки нет", "no such line"),
                total=total,
                first=first,
            )

        return EditCellRangeCommand(
            block_id=block.id,
            cell_id=cell_id,
            first_line=first,
            last_line=last,
            replacement=str(arguments.get("replacement", "")),
        )


class ResetBlockTool(ClientTool):
    """Возврат блока к заготовке."""

    name = "reset_block"
    running_label = Phrase("Возвращаю заготовку…", "Restoring the starter code…")
    description = Phrase(
        "Вернуть блок к исходной заготовке. Работа читателя при этом теряется, "
        "поэтому интерфейс спросит подтверждения. Не способ «починить» код: "
        "сначала разберись, что не так.",
        "Return the block to its starter code. The reader's work is lost, so the interface "
        'asks for confirmation. It is not a way to "fix" code: first work out what is wrong.',
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"block_id": BLOCK_FIELD},
        "required": ["block_id"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает сброс блока."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block
        return ResetBlockCommand(block_id=block.id)


class RestorePreviousCodeTool(ClientTool):
    """Откат собственной правки."""

    name = "restore_previous_code"
    running_label = Phrase("Возвращаю прежний код…", "Restoring the previous code…")
    description = Phrase(
        "Вернуть код, который был в блоке до твоей правки. Пользуйся, когда "
        "твоя правка сделала хуже: прежнее состояние вернётся целиком, и "
        "чинить придётся с него, а не поверх испорченного. Работу читателя "
        "этим не откатить — только свою.",
        "Restore the code the block had before your edit. Use it when your edit made "
        "things worse: the previous state comes back whole, and you fix from there, not on "
        "top of the damage. This cannot roll back the reader's work — only your own.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"block_id": BLOCK_FIELD},
        "required": ["block_id"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает откат.

        Помнит прежний код браузер: на сервере его нет — снимок страницы
        приезжает раз в ход и знает только то, что лежит в блоке сейчас.
        """
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block
        return RestorePreviousCodeCommand(block_id=block.id)


def build_hand_tools(locale: Locale) -> dict[str, ClientTool]:
    """Инструменты, которыми агент правит и запускает код."""
    tools: list[ClientTool] = [
        WriteCodeTool(locale),
        EditCellRangeTool(locale),
        AppendCellTool(locale),
        InsertCellTool(locale),
        MoveCellTool(locale),
        StopExecutionTool(locale),
        RestartKernelTool(locale),
        InstallPackagesTool(locale),
        DeleteCellTool(locale),
        SetCellKindTool(locale),
        RestorePreviousCodeTool(locale),
        RunBlockTool(locale),
        RunAllTool(locale),
        CheckExerciseTool(locale),
        ResetBlockTool(locale),
    ]
    return {tool.name: tool for tool in tools}
