"""Разговор с читателем и остаток каталога §5.

Группа F — то, чем агент обращается к человеку, а не к его странице: спросить,
отчитаться, попроситься в заметки. Здесь же две руки, которых не хватало
группе B: смена вида ячейки и откат собственной правки.

Общее у всех — граница дозволенного. Вопрос без выбора не вопрос; заметка вне
материала некуда не ложится; откатывать чужую работу нельзя, а свою — можно, и
помнит её браузер, а не сервер.
"""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.commands import (
    AskUserCommand,
    RecordNoteCommand,
    RestorePreviousCodeCommand,
    SetCellKindCommand,
)
from app.features.leo.dialogue import (
    MAX_STEP_CHARS,
    build_dialogue_tools,
    build_report_tools,
)
from app.features.leo.hands import build_hand_tools
from app.features.leo.page import LabBlockSnapshot, LabCellView, PageContext
from app.features.leo.tools import ToolResult
from app.shared.enums import Locale

TALK = build_dialogue_tools(Locale.RU)
REPORT = build_report_tools(Locale.RU)
HANDS = build_hand_tools(Locale.RU)


def notebook() -> LabBlockSnapshot:
    """Ноутбук с кодовой и текстовой ячейкой."""
    return LabBlockSnapshot(
        id="nb",
        kind="notebook",
        title="Ноутбук",
        language="python",
        code="print(1)",
        cells=[
            LabCellView(id="c1", kind="code", source="print(1)", executed=True),
            LabCellView(id="c2", kind="text", source="Пояснение", executed=False),
        ],
    )


def page(*, article: str | None = None) -> PageContext:
    """Страница с ноутбуком; при желании — страница материала."""
    return PageContext(
        route="/blog/stl" if article else "/lab",
        article_slug=article,
        blocks=[notebook()],
        active_block_id="nb",
    )


def talk(tool: str, page_context: PageContext | None, **arguments: object) -> object:
    """Собирает команду инструментом разговора."""
    return TALK[tool].build(page_context, dict(arguments))


def hand(tool: str, page_context: PageContext | None, **arguments: object) -> object:
    """Собирает команду рукой."""
    return HANDS[tool].build(page_context, dict(arguments))


# --- Каталог ---


def test_the_catalogue_is_complete() -> None:
    """Каталог §5 закрыт: групп без единого инструмента не осталось."""
    assert set(TALK) | set(REPORT) == {"ask_user", "record_note", "report_step"}
    assert {"set_cell_kind", "restore_previous_code"} <= set(HANDS)


# --- Вопрос ---


def test_a_question_carries_its_options() -> None:
    """Вопрос уходит вариантами: выбрать проще, чем формулировать."""
    command = talk("ask_user", page(), question="Какой блок решаем?", options=["Первый", "Второй"])

    assert isinstance(command, AskUserCommand)
    assert command.options == ["Первый", "Второй"]


def test_a_question_without_a_choice_is_not_a_question() -> None:
    """Один вариант — это утверждение с кнопкой, а не вопрос."""
    command = talk("ask_user", page(), question="Продолжаем?", options=["Да"])

    assert isinstance(command, ToolResult)
    assert "вопрос без вариантов" in command.summary


def test_repeated_options_do_not_make_a_choice() -> None:
    """Два одинаковых варианта — тоже не выбор."""
    command = talk("ask_user", page(), question="Какой год?", options=["2024", "2024"])

    assert isinstance(command, ToolResult)
    assert "вопрос без вариантов" in command.summary


def test_a_question_does_not_need_a_page() -> None:
    """Спросить читателя можно и там, где страница не приехала."""
    command = talk("ask_user", None, question="Какой блок?", options=["Первый", "Второй"])

    assert isinstance(command, AskUserCommand)


# --- Отчёт ---


async def test_a_step_is_what_the_reader_sees(session: AsyncSession) -> None:
    """Сводка инструмента и есть строка в панели.

    Отдельного канала для отчёта нет и не нужно: узел исполнения уже кладёт
    сводку каждого инструмента в поток шагов.
    """
    result = await REPORT["report_step"].run(session, {"text": "Обдумываю план решения"})

    assert result.summary == "Обдумываю план решения"


async def test_a_step_is_a_line_not_a_paragraph(session: AsyncSession) -> None:
    """Длинный отчёт — это вторая копия ответа, а не отчёт."""
    result = await REPORT["report_step"].run(session, {"text": "и " * 200})

    assert len(result.summary) <= MAX_STEP_CHARS


async def test_an_empty_step_is_refused(session: AsyncSession) -> None:
    """Пустую строку читателю показывать нечего."""
    result = await REPORT["report_step"].run(session, {"text": "   "})

    assert result.summary == "пустой шаг"


# --- Заметка ---


def test_a_note_is_bound_to_a_material() -> None:
    """Заметка привязана к материалу, и вне его её некуда положить."""
    command = talk("record_note", page(), text="Оконные функции считают по рамке")

    assert isinstance(command, ToolResult)
    assert "это не страница материала" in command.summary


def test_a_note_on_an_article_reaches_the_browser() -> None:
    """А на материале — уходит в браузер, где читателя спросят о согласии."""
    command = talk("record_note", page(article="stl"), text="Про рамку окна")

    assert isinstance(command, RecordNoteCommand)
    assert command.text == "Про рамку окна"


def test_an_empty_note_is_refused() -> None:
    """Пустую заметку сохранять незачем."""
    command = talk("record_note", page(article="stl"), text="  ")

    assert isinstance(command, ToolResult)
    assert "пустая заметка" in command.summary


# --- Вид ячейки ---


def test_a_cell_changes_its_kind() -> None:
    """Пояснение — это текстовая ячейка, а не комментарии поверх кода."""
    command = hand("set_cell_kind", page(), block_id="nb", cell_id="c1", kind="text")

    assert isinstance(command, SetCellKindCommand)
    assert command.kind == "text"


def test_a_cell_already_of_that_kind_is_left_alone() -> None:
    """Менять вид на тот же — это шаг, потраченный впустую."""
    command = hand("set_cell_kind", page(), block_id="nb", cell_id="c2", kind="text")

    assert isinstance(command, ToolResult)
    assert "и так такая" in command.summary


def test_an_unknown_kind_is_refused() -> None:
    """Видов у ячейки два, и третьего не бывает."""
    command = hand("set_cell_kind", page(), block_id="nb", cell_id="c1", kind="markdown")

    assert isinstance(command, ToolResult)
    assert "такого вида нет" in command.summary


# --- Откат ---


def test_a_rollback_reaches_the_browser() -> None:
    """Прежний код помнит браузер: на сервере его нет.

    Снимок страницы приезжает раз в ход и знает только то, что лежит в блоке
    сейчас, — поэтому решение «откатывать нечего» принимает та сторона.
    """
    command = hand("restore_previous_code", page(), block_id="nb")

    assert isinstance(command, RestorePreviousCodeCommand)
    assert command.block_id == "nb"


def test_a_rollback_needs_a_block_that_exists() -> None:
    """Откатывать несуществующий блок незачем."""
    command = hand("restore_previous_code", page(), block_id="нет-такого")

    assert isinstance(command, ToolResult)
    assert "нет" in command.summary


# --- Контракт с фронтендом ---


@pytest.mark.parametrize(
    ("command", "shape"),
    [
        (
            AskUserCommand(question="Какой блок?", options=["Первый", "Второй"]),
            {"type": "ask_user", "question": "Какой блок?", "options": ["Первый", "Второй"]},
        ),
        (
            RecordNoteCommand(text="Про рамку"),
            {"type": "record_note", "text": "Про рамку", "comment": None},
        ),
        (
            SetCellKindCommand(block_id="nb", cell_id="c1", kind="text"),
            {"type": "set_cell_kind", "block_id": "nb", "cell_id": "c1", "kind": "text"},
        ),
        (
            RestorePreviousCodeCommand(block_id="nb"),
            {"type": "restore_previous_code", "block_id": "nb"},
        ),
    ],
    ids=["ask_user", "record_note", "set_cell_kind", "restore_previous_code"],
)
def test_command_shapes_match_the_contract(
    command: AskUserCommand | RecordNoteCommand | SetCellKindCommand | RestorePreviousCodeCommand,
    shape: dict[str, object],
) -> None:
    """Формы команд — то, что разбирают типы фронтенда, поле в поле."""
    assert command.model_dump() == shape
