"""Языковая изоляция: всё, что инструменты говорят модели и читателю, — на языке версии.

Описание инструмента читает модель, подпись шага и сводку — читатель, отказ —
и тот и другой. Модель, которой описали инструменты по-русски, по-русски и
отвечает, поэтому у английской версии здесь не должно быть ни одной
кириллической буквы: ни в схеме, ни в подписи, ни в результате вызова.
Обратная проверка у русской версии мягче, но осмысленна: описание и подпись
без единой русской буквы — забытый перевод.
"""

import json
import re
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.lab.schemas import LabExerciseBrief
from app.features.leo.blog_tools import build_toolbox
from app.features.leo.content import build_content_tools
from app.features.leo.data_tools import build_data_tools
from app.features.leo.dialogue import build_dialogue_tools, build_report_tools
from app.features.leo.hands import build_hand_tools
from app.features.leo.inspection import build_inspection_tools
from app.features.leo.navigation import build_client_tools
from app.features.leo.page import BlockResult, LabBlockSnapshot, LabCellView, PageContext
from app.features.leo.perception import build_page_tools
from app.features.leo.tools import ClientTool, PageTool, Spoken, Tool, ToolResult
from app.shared.enums import Locale

CYRILLIC = re.compile(r"[А-Яа-яЁё]")


def everything(locale: Locale) -> dict[str, Spoken]:
    """Все инструменты, которые агент может предложить модели."""
    return {
        **build_toolbox(locale, None),
        **build_data_tools(locale),
        **build_content_tools(locale),
        **build_report_tools(locale),
        **build_page_tools(locale),
        **build_client_tools(locale),
        **build_hand_tools(locale),
        **build_inspection_tools(locale),
        **build_dialogue_tools(locale),
    }


def english_page(*, active: str = "nb") -> PageContext:
    """Страница английской версии с заданием и ноутбуком."""
    return PageContext(
        route="/en/blog/window-functions",
        blocks=[
            LabBlockSnapshot(
                id="ex",
                kind="exercise",
                title="Top films",
                language="sql",
                dataset_id="dvdrental",
                exercise=LabExerciseBrief(id="ex", title="Top films", statement="Find them."),
                code="SELECT 1",
                last_result=BlockResult(status="success"),
            ),
            LabBlockSnapshot(
                id="nb",
                kind="notebook",
                title="Notebook",
                language="python",
                cells=[LabCellView(id="c1", kind="code", source="x = 1", executed=False)],
            ),
            LabBlockSnapshot(id="con", kind="console", title="Console", language="python"),
        ],
        active_block_id=active,
    )


def test_every_tool_is_described_to_the_english_model_in_english() -> None:
    """Схема, описание, описания аргументов и подпись шага — без кириллицы."""
    for name, tool in everything(Locale.EN).items():
        schema = json.dumps(tool.schema(), ensure_ascii=False)
        assert not CYRILLIC.search(schema), name
        assert not CYRILLIC.search(tool.label()), name


def test_every_tool_is_described_to_the_russian_model_in_russian() -> None:
    """Зеркало: у русской версии описание и подпись — не забытый английский."""
    for name, tool in everything(Locale.RU).items():
        assert CYRILLIC.search(tool.schema()["function"]["description"]), name
        label = tool.label()
        assert label == "…" or CYRILLIC.search(label), name


def test_both_versions_offer_the_same_tools() -> None:
    """Язык меняет слова, а не набор: иначе версии разошлись бы в умениях."""
    assert set(everything(Locale.EN)) == set(everything(Locale.RU))


def _calls() -> list[dict[str, Any]]:
    """Аргументы, на которых инструменты отказывают или отвечают по снимку."""
    return [
        {},
        {"block_id": "missing"},
        {"block_id": "ex"},
        {"block_id": "nb"},
        {"block_id": "con"},
        {"block_id": "nb", "cell_id": "missing"},
        {"block_id": "nb", "cell_id": "c1", "kind": "code"},
        {"block_id": "nb", "cell_id": "c1", "direction": -1},
        {"block_id": "nb", "first_line": 5, "last_line": 1, "replacement": ""},
        {"block_id": "nb", "packages": ["torch; rm -rf /"]},
        {"block_id": "ex", "name": "film", "limit": 999},
        {"block_id": "nb", "name": ""},
        {"question": "", "options": []},
        {"question": "Which one?", "options": ["a"]},
        {"route": "https://elsewhere.example"},
        {"slug": ""},
        {"text": ""},
    ]


@pytest.mark.parametrize("page", [None, english_page(), english_page(active="ex")])
def test_page_and_browser_tools_answer_the_english_reader_in_english(
    page: PageContext | None,
) -> None:
    """Отказы и ответы по снимку страницы — по-английски на любых аргументах."""
    for name, tool in everything(Locale.EN).items():
        for arguments in _calls():
            if isinstance(tool, PageTool):
                result: object = tool.read(page, arguments)
            elif isinstance(tool, ClientTool):
                result = tool.build(page, arguments)
            else:
                continue
            if isinstance(result, ToolResult):
                text = result.content + result.summary
                assert not CYRILLIC.search(text), (name, arguments, text)


async def test_server_tools_answer_the_english_reader_in_english(session: AsyncSession) -> None:
    """Серверные инструменты на пустом каталоге: отказы и пустые выдачи — по-английски."""
    arguments: dict[str, dict[str, Any]] = {
        "search_blog": {"query": "vector"},
        "read_article": {"slug": "no-such-post"},
        "list_series": {"series_slug": "no-such-series"},
        "recommend_next": {"limit": 3},
        "list_datasets": {},
        "get_dataset_schema": {"dataset_id": "no-such-dataset"},
        "find_exercises": {"topic": "window functions"},
        "read_exercise": {"exercise_id": "sql-actors-1977-brazil"},
        "get_article_section": {"slug": "no-such-post", "heading": "intro"},
        "explain_error_from_materials": {"traceback": "NameError: name 'df' is not defined"},
        "report_step": {"text": ""},
    }
    for name, tool in everything(Locale.EN).items():
        if not isinstance(tool, Tool):
            continue
        result = await tool.run(session, arguments[name])
        text = result.content + result.summary + json.dumps(result.citations)
        assert not CYRILLIC.search(text), (name, text)


async def test_dataset_cards_reach_the_english_reader_in_english(session: AsyncSession) -> None:
    """Карточки наборов — редакторский текст, и у английской версии он свой."""
    found = await build_data_tools(Locale.EN)["list_datasets"].run(session, {})

    assert "dvdrental" in found.content
    assert "DVD rental" in found.content
    assert not CYRILLIC.search(found.content)


async def test_exercises_do_not_exist_for_the_english_reader(session: AsyncSession) -> None:
    """Заданий на английском нет — поиск и чтение отвечают как на пустоту."""
    tools = build_content_tools(Locale.EN)

    found = await tools["find_exercises"].run(session, {"language": "sql"})
    read = await tools["read_exercise"].run(session, {"exercise_id": "anything"})

    assert "No exercises found" in found.content
    assert "There is no exercise" in read.content
    assert not CYRILLIC.search(found.content + read.content)


async def test_report_step_and_question_refuse_a_foreign_language() -> None:
    """Шаг и вопрос читателю на чужом языке не показываются, модели говорят почему."""
    step = await build_report_tools(Locale.EN)["report_step"].run(
        None,  # type: ignore[arg-type]
        {"text": "Пишу запрос к таблице фильмов"},
    )
    question = build_dialogue_tools(Locale.EN)["ask_user"].build(
        english_page(),
        {"question": "Какой блок решать?", "options": ["первый", "второй"]},
    )
    russian = await build_report_tools(Locale.RU)["report_step"].run(
        None,  # type: ignore[arg-type]
        {"text": "Пишу запрос к таблице фильмов"},
    )

    assert step.summary == "…"
    assert "not in English" in step.content
    assert isinstance(question, ToolResult)
    assert "not in English" in question.content
    assert russian.summary == "Пишу запрос к таблице фильмов"
