"""Руки агента: запуск, проверка и среда исполнения.

Запустить блок, весь ноутбук, отправить решение на проверку, остановить счёт,
перезапустить ядро и поставить пакеты. Всё это исполняет браузер; здесь
собирается команда или готовый отказ — по снимку страницы, не беспокоя ту
сторону.
"""

from typing import Any, ClassVar

from app.features.lab.requirements import RequirementError, parse_requirements
from app.features.leo.commands import (
    CheckExerciseCommand,
    InstallPackagesCommand,
    LeoCommand,
    RestartKernelCommand,
    RunAllCommand,
    RunBlockCommand,
    StopExecutionCommand,
)
from app.features.leo.i18n import Phrase
from app.features.leo.language import shown
from app.features.leo.page import PageContext
from app.features.leo.targets import BLOCK_FIELD, cell_absent, notebook, target
from app.features.leo.tools import ClientTool, ToolResult

_BLOCK_ONLY: dict[str, Any] = {
    "type": "object",
    "properties": {"block_id": BLOCK_FIELD},
    "required": ["block_id"],
}
UNPARSED = Phrase("имя не разобрано ({names})", "a name did not parse ({names})")
NO_CELLS_STEP = Phrase("в блоке нет ячеек", "block has no cells")


class RunBlockTool(ClientTool):
    """Запуск блока или отдельной ячейки."""

    name = "run_block"
    running_label = Phrase("Запускаю…", "Running…")
    description = Phrase(
        "Запустить код блока и получить фактический результат: таблицу, печать "
        "или traceback. Вызывай всегда после того, как вписал код: "
        "непроверенный код называть решением нельзя.",
        "Run the block's code and get the actual result: a table, printed output or a "
        "traceback. Always call it after writing code: unverified code must not be "
        "called a solution.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "block_id": BLOCK_FIELD,
            "cell_id": {
                "type": "string",
                "description": Phrase(
                    "Ячейка ноутбука, если нужна конкретная",
                    "A notebook cell, if a specific one is needed",
                ),
            },
        },
        "required": ["block_id"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает запуск."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block

        cell_id = str(arguments.get("cell_id", "")).strip() or None
        if cell_id is not None and (refusal := cell_absent(block, cell_id, self.locale)):
            return refusal
        return RunBlockCommand(block_id=block.id, cell_id=cell_id)


class RunAllTool(ClientTool):
    """Запуск всех ячеек ноутбука."""

    name = "run_all"
    running_label = Phrase("Выполняю все ячейки…", "Running all cells…")
    description = Phrase(
        "Выполнить все ячейки ноутбука по порядку. Нужно после правки ячейки, "
        "от которой зависят следующие: ядро с состоянием, и переменная из "
        "ячейки выше живёт до перезапуска.",
        "Run all notebook cells in order. Needed after editing a cell the following ones "
        "depend on: the kernel has state, and a variable from a cell above lives until "
        "a restart.",
    )
    parameters: ClassVar[dict[str, Any]] = _BLOCK_ONLY

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает запуск всего ноутбука."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block
        if block.kind != "notebook":
            return self.refuse(
                Phrase(
                    "У блока «{title}» ячеек нет — запускать по очереди нечего.",
                    'Block "{title}" has no cells — there is nothing to run in order.',
                ),
                NO_CELLS_STEP,
                title=block.title or block.id,
            )
        return RunAllCommand(block_id=block.id)


class CheckExerciseTool(ClientTool):
    """Проверка решения задания."""

    name = "check_exercise"
    running_label = Phrase("Отправляю на проверку…", "Sending for checking…")
    description = Phrase(
        "Отправить решение на проверку и получить вердикт по пунктам. "
        "Единственный способ узнать, зачтено ли задание: своего мнения о "
        "зачёте у тебя нет. Вызывай после успешного запуска.",
        "Send the solution to the checker and get an itemised verdict. The only way to "
        "know whether an exercise passed: you have no opinion of your own on it. Call it "
        "after a successful run.",
    )
    parameters: ClassVar[dict[str, Any]] = _BLOCK_ONLY

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает проверку."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block
        if block.kind != "exercise":
            return self.refuse(
                Phrase(
                    "Блок «{title}» — это {kind}, зачитывать в нём нечего.",
                    'Block "{title}" is a {kind}; there is nothing to check in it.',
                ),
                Phrase("у блока нет задания", "block has no exercise"),
                title=block.title or block.id,
                kind=block.kind,
            )
        return CheckExerciseCommand(block_id=block.id)


class StopExecutionTool(ClientTool):
    """Остановка счёта."""

    name = "stop_execution"
    running_label = Phrase("Останавливаю счёт…", "Stopping the run…")
    description = Phrase(
        "Прервать выполняющийся код. Ничего не теряет: остановленное просто не "
        "досчиталось. Нужно, когда запуск явно ушёл не туда — бесконечный цикл "
        "или запрос, который считается слишком долго.",
        "Interrupt running code. Nothing is lost: what was stopped simply did not finish. "
        "Needed when a run has clearly gone wrong — an endless loop or a query that takes "
        "far too long.",
    )
    parameters: ClassVar[dict[str, Any]] = _BLOCK_ONLY

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает остановку."""
        block = target(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block
        return StopExecutionCommand(block_id=block.id)


class RestartKernelTool(ClientTool):
    """Перезапуск ядра ноутбука."""

    name = "restart_kernel"
    running_label = Phrase("Перезапускаю ядро…", "Restarting the kernel…")
    description = Phrase(
        "Перезапустить ядро: все переменные теряются, интерфейс спросит "
        "подтверждения. Это выход из испорченного состояния, а не способ "
        "починить ошибку. После перезапуска ячейки надо переиграть с начала — "
        "накапливать костыли поверх сломанного состояния хуже.",
        "Restart the kernel: all variables are lost, and the interface asks for "
        "confirmation. It is a way out of a broken state, not a way to fix an error. After "
        "a restart replay the cells from the top — piling workarounds on a broken state is "
        "worse.",
    )
    parameters: ClassVar[dict[str, Any]] = _BLOCK_ONLY

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает перезапуск ядра."""
        block = notebook(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block
        return RestartKernelCommand(block_id=block.id)


class InstallPackagesTool(ClientTool):
    """Установка пакетов в песочницу читателя."""

    name = "install_packages"
    running_label = Phrase("Ставлю пакеты…", "Installing packages…")
    description = Phrase(
        "Поставить недостающие пакеты в песочницу. Меняет окружение и стоит "
        "трафика, поэтому интерфейс спросит подтверждения. Это шаг плана, а не "
        "деталь: сначала убедись, что пакета действительно нет — ImportError в "
        "выводе, а не догадка.",
        "Install missing packages into the sandbox. It changes the environment and costs "
        "traffic, so the interface asks for confirmation. It is a step of the plan, not a "
        "detail: first make sure the package is really missing — an ImportError in the "
        "output, not a guess.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "block_id": BLOCK_FIELD,
            "packages": {
                "type": "array",
                "items": {"type": "string"},
                "description": Phrase(
                    "Имена пакетов: numpy, pandas==2.1.0, uvicorn[standard]",
                    "Package names: numpy, pandas==2.1.0, uvicorn[standard]",
                ),
            },
        },
        "required": ["block_id", "packages"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает установку, разобрав имена тем же кодом, что и установщик."""
        block = notebook(page, arguments, self.locale)
        if isinstance(block, ToolResult):
            return block

        raw = arguments.get("packages")
        names = [str(item) for item in raw] if isinstance(raw, list) else []
        try:
            packages = parse_requirements(names)
        except RequirementError as refusal:
            # Отказ установщика объясняет, что не так с именем; на языке
            # читателя он уходит модели как есть, на чужом — общей фразой.
            reason = str(refusal)
            if not shown(reason, self.locale):
                reason = self.say(UNPARSED, names=", ".join(names) or "—")
            return self.refuse(
                Phrase(
                    "Так пакеты не ставятся: {reason}.",
                    "Packages cannot be installed like this: {reason}.",
                ),
                Phrase("не разобрал имя пакета", "could not parse a package name"),
                reason=reason,
            )
        return InstallPackagesCommand(block_id=block.id, packages=packages)
