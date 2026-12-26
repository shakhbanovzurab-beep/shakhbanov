"""Среда целиком: ячейки, ядро, установка пакетов.

Ноутбук — не редактор, а ядро с состоянием, и агент обязан это учитывать:
порядок ячеек значим, переменная из невыполненной ячейки не существует,
перезапуск теряет всё. Проверяется, что инструменты отказывают там, где
действие бессмысленно, — до похода в браузер, а не после.
"""

import pytest

from app.features.lab.limits import MAX_PACKAGES_PER_INSTALL
from app.features.lab.requirements import RequirementError, parse_requirements
from app.features.leo.commands import (
    InsertCellCommand,
    InstallPackagesCommand,
    MoveCellCommand,
    RestartKernelCommand,
    StopExecutionCommand,
)
from app.features.leo.hands import build_hand_tools
from app.features.leo.page import LabCellView
from app.features.leo.prompts import default_prompt
from app.features.leo.tools import ToolResult
from app.shared.enums import Locale
from tests.test_leo_perception import page

HANDS = build_hand_tools(Locale.RU)


# --- Ячейки --------------------------------------------------------------


def test_insert_cell_needs_a_notebook() -> None:
    assert isinstance(HANDS["insert_cell"].build(page(), {"block_id": "b2"}), InsertCellCommand)

    refused = HANDS["insert_cell"].build(page(), {"block_id": "b1"})
    assert isinstance(refused, ToolResult)
    assert "ячеек и ядра у него нет" in refused.content


def test_insert_cell_checks_the_anchor_exists() -> None:
    ok = HANDS["insert_cell"].build(page(), {"block_id": "b2", "after_cell_id": "c1"})
    assert isinstance(ok, InsertCellCommand)
    assert ok.after_cell_id == "c1"

    refused = HANDS["insert_cell"].build(page(), {"block_id": "b2", "after_cell_id": "нет"})
    assert isinstance(refused, ToolResult)


def test_move_cell_knows_the_order_from_the_snapshot() -> None:
    """Снимок уже здесь: спрашивать браузер о невозможной перестановке незачем."""
    down = HANDS["move_cell"].build(page(), {"block_id": "b2", "cell_id": "c1", "direction": 1})
    assert isinstance(down, MoveCellCommand)
    assert down.direction == 1

    first_up = HANDS["move_cell"].build(
        page(), {"block_id": "b2", "cell_id": "c1", "direction": -1}
    )
    assert isinstance(first_up, ToolResult)
    assert "первая" in first_up.content

    last_down = HANDS["move_cell"].build(
        page(), {"block_id": "b2", "cell_id": "c2", "direction": 1}
    )
    assert isinstance(last_down, ToolResult)
    assert "последняя" in last_down.content


# --- Ядро ----------------------------------------------------------------


def test_stop_works_on_any_block() -> None:
    """Остановить счёт можно и в задании, и в консоли: ядро для этого не нужно."""
    for block_id in ("b1", "b2"):
        built = HANDS["stop_execution"].build(page(), {"block_id": block_id})
        assert isinstance(built, StopExecutionCommand), block_id


def test_restart_needs_a_kernel() -> None:
    assert isinstance(
        HANDS["restart_kernel"].build(page(), {"block_id": "b2"}),
        RestartKernelCommand,
    )

    refused = HANDS["restart_kernel"].build(page(), {"block_id": "b1"})
    assert isinstance(refused, ToolResult)


def test_a_cell_starts_unexecuted() -> None:
    """Переменной из невыполненной ячейки в ядре нет, и это должно быть видно."""
    assert LabCellView(id="c1", kind="code").executed is False


# --- Установка пакетов ---------------------------------------------------


def test_install_parses_names_the_same_way_the_installer_does() -> None:
    built = HANDS["install_packages"].build(
        page(),
        {"block_id": "b2", "packages": ["torch", "pandas==2.1.0", "uvicorn[standard]"]},
    )

    assert isinstance(built, InstallPackagesCommand)
    assert built.packages == ["torch", "pandas==2.1.0", "uvicorn[standard]"]


@pytest.mark.parametrize(
    "name",
    [
        "torch; rm -rf /",
        "--index-url http://зло",
        "https://example.com/pkg.whl",
        "../../etc/passwd",
    ],
)
def test_install_refuses_anything_that_is_not_a_package_name(name: str) -> None:
    """Имя разбирается формой, а не экранируется: не разобралось — отказ."""
    built = HANDS["install_packages"].build(page(), {"block_id": "b2", "packages": [name]})

    assert isinstance(built, ToolResult)
    assert "не похоже на имя пакета" in built.content


def test_install_refuses_an_empty_list() -> None:
    built = HANDS["install_packages"].build(page(), {"block_id": "b2", "packages": []})

    assert isinstance(built, ToolResult)


def test_install_refuses_too_many_at_once() -> None:
    names = [f"pkg{n}" for n in range(MAX_PACKAGES_PER_INSTALL + 1)]

    built = HANDS["install_packages"].build(page(), {"block_id": "b2", "packages": names})

    assert isinstance(built, ToolResult)
    assert "не больше" in built.content


def test_install_needs_a_notebook() -> None:
    """`%pip install` исполняется ячейкой; у задания ячеек нет."""
    built = HANDS["install_packages"].build(page(), {"block_id": "b1", "packages": ["torch"]})

    assert isinstance(built, ToolResult)


def test_the_shared_parser_rebuilds_names_instead_of_trusting_them() -> None:
    assert parse_requirements(["  numpy  "]) == ["numpy"]
    with pytest.raises(RequirementError):
        parse_requirements(["numpy>=2"])


# --- Что агент знает о среде ---------------------------------------------


@pytest.mark.parametrize("locale", [Locale.RU, Locale.EN])
def test_the_prompt_teaches_the_environment(locale: Locale) -> None:
    """Знание среды — часть промпта, а не надежда на то, что модель догадается."""
    prompt = default_prompt(locale)

    for marker in ("check_exercise", "restart_kernel", "PySpark"):
        assert marker in prompt


def test_the_prompt_forbids_fitting_the_answer_to_the_checker() -> None:
    """Подгонка под проверку — дефект грубее нерешённого задания."""
    assert "подгонять результат под проверку" in default_prompt(Locale.RU)
    assert "fit the answer to the checker" in default_prompt(Locale.EN)
