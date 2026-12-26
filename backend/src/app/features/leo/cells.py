"""Руки агента: ячейки ноутбука.

Дописать, вставить, передвинуть, удалить ячейку и сменить её вид. В ядре с
состоянием порядок ячеек значим, поэтому всё, что его меняет, сверяется со
снимком страницы до команды: ячейки, которой нет в снимке, нет и в браузере.
"""

from typing import Any, ClassVar

from app.features.leo.commands import (
    AppendCellCommand,
    DeleteCellCommand,
    InsertCellCommand,
    LeoCommand,
    MoveCellCommand,
    SetCellKindCommand,
)
from app.features.leo.i18n import Phrase
from app.features.leo.page import PageContext
from app.features.leo.targets import BLOCK_FIELD, cell_absent, notebook, target
from app.features.leo.tools import ClientTool, ToolResult

_KIND_FIELD: dict[str, Any] = {"type": "string", "enum": ["code", "text"]}
_SOURCE_FIELD: dict[str, Any] = {
    "type": "string",
    "description": Phrase("Содержимое ячейки", "Cell contents"),
}
_CELL_FIELD: dict[str, Any] = {
    "type": "string",
    "description": Phrase("Ячейка ноутбука", "Notebook cell"),
}


class AppendCellTool(ClientTool):
    """Новая ячейка в конце ноутбука."""

    name = "append_cell"
    running_label = Phrase("Добавляю ячейку…", "Adding a cell…")
    description = Phrase(
        "Дописать ячейку в конец ноутбука: код или текст. Ничего не затирает, "
        "поэтому подтверждения не требует. Разбивай решение на ячейки так же, "
        "как это сделал бы человек: данные, модель, обучение, оценка. "
        "Текстовые ячейки и комментарии — по-русски.",
        "Append a cell to the end of the notebook: code or text. It overwrites nothing, so "
        "it needs no confirmation. Split the solution into cells the way a person would: "
        "data, model, training, evaluation. Text cells and comments in English.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"block_id": BLOCK_FIELD, "kind": _KIND_FIELD, "source": _SOURCE_FIELD},
        "required": ["block_id"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает добавление ячейки."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block
        if block.kind != "notebook":
            return self.refuse(
                Phrase(
                    "У блока «{title}» ячеек нет — это {kind}.",
                    'Block "{title}" has no cells — it is a {kind}.',
                ),
                Phrase("в блоке нет ячеек", "block has no cells"),
                title=block.title or block.id,
                kind=block.kind,
            )

        kind = arguments.get("kind")
        return AppendCellCommand(
            block_id=block.id,
            kind="text" if kind == "text" else "code",
            source=str(arguments.get("source", "")),
        )


class InsertCellTool(ClientTool):
    """Вставка ячейки в середину ноутбука."""

    name = "insert_cell"
    running_label = Phrase("Вставляю ячейку…", "Inserting a cell…")
    description = Phrase(
        "Вставить ячейку сразу после названной. Без указания — в начало. "
        "Ничего не затирает. Нужно, когда шаг забыт: переписывать ноутбук "
        "целиком ради одной пропущенной ячейки незачем.",
        "Insert a cell right after the named one; without one, at the top. It overwrites "
        "nothing. Needed when a step was forgotten: there is no point rewriting the whole "
        "notebook for one missing cell.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "block_id": BLOCK_FIELD,
            "after_cell_id": {
                "type": "string",
                "description": Phrase("После какой ячейки вставить", "Which cell to insert after"),
            },
            "kind": _KIND_FIELD,
            "source": _SOURCE_FIELD,
        },
        "required": ["block_id"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает вставку ячейки."""
        block = notebook(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block

        after = str(arguments.get("after_cell_id", "")).strip() or None
        if after is not None and (refusal := cell_absent(block, after, self.locale)):
            return refusal
        return InsertCellCommand(
            block_id=block.id,
            after_cell_id=after,
            kind="text" if arguments.get("kind") == "text" else "code",
            source=str(arguments.get("source", "")),
        )


class MoveCellTool(ClientTool):
    """Перестановка ячейки."""

    name = "move_cell"
    running_label = Phrase("Переставляю ячейку…", "Moving a cell…")
    description = Phrase(
        "Передвинуть ячейку на одну позицию: -1 выше, 1 ниже. В ядре с "
        "состоянием порядок значим — переменная из ячейки выше существует, из "
        "ячейки ниже ещё нет.",
        "Move a cell by one position: -1 up, 1 down. In a kernel with state the order "
        "matters — a variable from a cell above exists, one from a cell below does not yet.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "block_id": BLOCK_FIELD,
            "cell_id": {
                "type": "string",
                "description": Phrase("Какую ячейку двигать", "Which cell to move"),
            },
            "direction": {"type": "integer", "enum": [-1, 1]},
        },
        "required": ["block_id", "cell_id", "direction"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает перестановку, зная порядок ячеек из снимка."""
        block = notebook(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block

        cell_id = str(arguments.get("cell_id", "")).strip()
        if (refusal := cell_absent(block, cell_id, self.locale)) is not None:
            return refusal

        direction = 1 if int(arguments.get("direction", 1)) > 0 else -1
        index = next(i for i, cell in enumerate(block.cells) if cell.id == cell_id)
        if index + direction < 0:
            return self.refuse(
                Phrase(
                    "Ячейку некуда двигать: она уже первая.",
                    "The cell cannot move: it is already the first.",
                ),
                Phrase("выше первой", "above the first"),
            )
        if index + direction >= len(block.cells):
            return self.refuse(
                Phrase(
                    "Ячейку некуда двигать: она уже последняя.",
                    "The cell cannot move: it is already the last.",
                ),
                Phrase("ниже последней", "below the last"),
            )
        return MoveCellCommand(block_id=block.id, cell_id=cell_id, direction=direction)


class DeleteCellTool(ClientTool):
    """Удаление ячейки."""

    name = "delete_cell"
    running_label = Phrase("Удаляю ячейку…", "Deleting a cell…")
    description = Phrase(
        "Удалить ячейку ноутбука. Если ячейку писал читатель, интерфейс спросит "
        "подтверждения. Свои собственные ячейки удаляй свободно.",
        "Delete a notebook cell. If the reader wrote the cell, the interface asks for "
        "confirmation. Delete your own cells freely.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "block_id": BLOCK_FIELD,
            "cell_id": {
                "type": "string",
                "description": Phrase("Идентификатор ячейки", "Cell identifier"),
            },
        },
        "required": ["block_id", "cell_id"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает удаление ячейки."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block

        cell_id = str(arguments.get("cell_id", "")).strip()
        if (refusal := cell_absent(block, cell_id, self.locale)) is not None:
            return refusal
        return DeleteCellCommand(block_id=block.id, cell_id=cell_id)


class SetCellKindTool(ClientTool):
    """Смена вида ячейки: код или текст."""

    name = "set_cell_kind"
    running_label = Phrase("Меняю вид ячейки…", "Changing the cell type…")
    description = Phrase(
        "Сделать ячейку кодовой или текстовой. Пояснение к разбору — это "
        "текстовая ячейка, а не комментарии поверх кода; и наоборот, код в "
        "текстовой ячейке не выполнится, сколько его ни запускай.",
        "Make a cell a code cell or a text cell. An explanation belongs in a text cell, "
        "not in comments over the code; and the other way round, code in a text cell will "
        "never run, however often you run it.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"block_id": BLOCK_FIELD, "cell_id": _CELL_FIELD, "kind": _KIND_FIELD},
        "required": ["block_id", "cell_id", "kind"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает смену вида ячейки."""
        block = notebook(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block

        cell_id = str(arguments.get("cell_id", "")).strip()
        if (refusal := cell_absent(block, cell_id, self.locale)) is not None:
            return refusal

        kind = str(arguments.get("kind", "")).strip()
        if kind not in {"code", "text"}:
            return self.refuse(
                Phrase(
                    "Вид «{kind}» ячейке не подходит: бывает code или text.",
                    'Kind "{kind}" does not fit a cell: it is code or text.',
                ),
                Phrase("«{kind}» — такого вида нет", '"{kind}" — no such kind'),
                kind=kind,
            )

        current = next(cell for cell in block.cells if cell.id == cell_id)
        if current.kind == kind:
            return self.refuse(
                Phrase("Ячейка «{cell}» и так {kind}.", 'Cell "{cell}" is already {kind}.'),
                Phrase("ячейка и так такая", "cell already is"),
                cell=cell_id,
                kind=kind,
            )
        return SetCellKindCommand(block_id=block.id, cell_id=cell_id, kind=kind)
