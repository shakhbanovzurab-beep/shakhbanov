"""Инструменты обучения: задания по теме и связь ошибки с материалом.

Главное здесь — что источник один. Задания агент читает из той же таблицы,
из которой их берёт витрина: копия в коде фронтенда разошлась бы с базой, и
агент указывал бы читателю на текст, которого тот не видит.

И второе: разбор ошибки ищет по материалам, а не объясняет вместо модели.
Трейсбек — плохой поисковый запрос, и из него сначала вынимается то, по чему
вообще имеет смысл искать.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.lab.models import Exercise
from app.features.leo.content import (
    build_content_tools,
    error_class,
    query_from,
    split_sections,
)
from app.models import Category, User
from app.shared.enums import Locale
from tests.conftest import make_post

API = "/api/v1/lab"
TOOLS = build_content_tools(Locale.RU)

TRACEBACK = """Traceback (most recent call last):
  File "<cell>", line 3, in <module>
    print(df.head())
          ^^
NameError: name 'df' is not defined"""


@pytest.fixture
async def catalogue(session: AsyncSession) -> list[Exercise]:
    """Три задания: два по SQL, одно по Python."""
    rows = [
        Exercise(
            slug="sql-windows",
            language="sql",
            title="Оконные функции",
            statement="Посчитайте скользящее среднее оконной функцией.",
            course="sql-analytics",
            article_slug="window-functions",
            position=1,
            solution="SELECT 1",
        ),
        Exercise(
            slug="sql-groups",
            language="sql",
            title="Группировка",
            statement="Сгруппируйте заказы по месяцам.",
            course="sql-basics",
            position=2,
            solution="SELECT 2",
        ),
        Exercise(
            slug="py-loops",
            language="python",
            title="Циклы",
            statement="Пройдите список и посчитайте сумму.",
            course="python-basics",
            position=3,
            solution="x = 1",
        ),
    ]
    session.add_all(rows)
    await session.commit()
    return rows


# --- Разбор текста -------------------------------------------------------


def test_sections_are_split_by_headings() -> None:
    sections = split_sections("лид\n\n## Первый\nтекст\n\n### Второй\nещё", Locale.RU)

    assert [title for title, _ in sections] == ["вступление", "Первый", "Второй"]
    assert sections[1][1] == "текст"


def test_a_text_without_headings_is_one_section() -> None:
    assert split_sections("просто текст", Locale.RU) == [("вступление", "просто текст")]


def test_error_class_is_taken_from_the_traceback() -> None:
    assert error_class(TRACEBACK) == "NameError"
    assert error_class("просто текст") is None


def test_the_query_is_the_error_class() -> None:
    """По блогу ищут класс ошибки, а не имя переменной читателя.

    В сообщении стоит `df` — переменная из ноутбука. В материалах её нет и
    быть не может, и поиск по всему сообщению не находит ничего.
    """
    query = query_from(TRACEBACK)

    assert query == "NameError"


def test_free_form_text_is_searched_as_it_is() -> None:
    """Прислали не трейсбек, а жалобу словами — ищем по ней."""
    assert query_from("у меня всё сломалось") == "у меня всё сломалось"


def test_an_empty_traceback_gives_no_query() -> None:
    assert query_from("   \n  ") == ""


# --- Поиск заданий -------------------------------------------------------


async def test_exercises_are_found_by_topic(
    session: AsyncSession,
    catalogue: list[Exercise],
) -> None:
    result = await TOOLS["find_exercises"].run(session, {"topic": "оконн"})

    assert "sql-windows" in result.content
    assert "sql-groups" not in result.content


async def test_exercises_are_found_by_the_statement_too(
    session: AsyncSession,
    catalogue: list[Exercise],
) -> None:
    """Читатель называет задачу по предметной области, а не по заголовку."""
    result = await TOOLS["find_exercises"].run(session, {"topic": "скользящее среднее"})

    assert "sql-windows" in result.content


async def test_exercises_are_narrowed_by_language(
    session: AsyncSession,
    catalogue: list[Exercise],
) -> None:
    result = await TOOLS["find_exercises"].run(session, {"language": "python"})

    assert "py-loops" in result.content
    assert "sql-" not in result.content


async def test_exercises_are_narrowed_by_article(
    session: AsyncSession,
    catalogue: list[Exercise],
) -> None:
    """«Где потренироваться» рядом с прочитанным материалом."""
    result = await TOOLS["find_exercises"].run(session, {"article_slug": "window-functions"})

    assert result.summary == "1 задание"
    assert "sql-windows" in result.content


async def test_nothing_found_is_said_plainly(
    session: AsyncSession,
    catalogue: list[Exercise],
) -> None:
    result = await TOOLS["find_exercises"].run(session, {"topic": "квантовая телепортация"})

    assert "не нашлось" in result.content


async def test_hidden_exercises_are_not_offered(session: AsyncSession) -> None:
    session.add(
        Exercise(slug="draft", language="sql", title="Черновик", statement="…", is_public=False),
    )
    await session.commit()

    result = await TOOLS["find_exercises"].run(session, {"topic": "Черновик"})

    assert "не нашлось" in result.content


# --- Чтение задания ------------------------------------------------------


async def test_exercise_is_read_with_its_requirements(
    session: AsyncSession,
    catalogue: list[Exercise],
) -> None:
    result = await TOOLS["read_exercise"].run(session, {"exercise_id": "sql-windows"})

    assert "скользящее среднее" in result.content


async def test_reading_never_returns_the_reference_solution(
    session: AsyncSession,
    catalogue: list[Exercise],
) -> None:
    """Эталон — половина ответа на задание, и наружу он не выходит."""
    result = await TOOLS["read_exercise"].run(session, {"exercise_id": "sql-windows"})

    assert "SELECT 1" not in result.content


async def test_a_missing_exercise_is_reported(session: AsyncSession) -> None:
    result = await TOOLS["read_exercise"].run(session, {"exercise_id": "нет-такого"})

    assert "нет" in result.content


# --- Раздел статьи -------------------------------------------------------


async def test_a_section_is_read_by_its_heading(
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    await make_post(
        session,
        author,
        slug="stl",
        title_ru="STL",
        category=category,
        body_md="Лид материала.\n\n## Разложение\nСезонность считается так.\n\n## Итоги\nВыводы.",
    )

    result = await TOOLS["get_article_section"].run(
        session,
        {"slug": "stl", "heading": "разложение"},
    )

    assert "Сезонность считается так" in result.content
    assert "Выводы" not in result.content
    assert result.citations[0]["slug"] == "stl"


async def test_a_missing_section_lists_what_there_is(
    session: AsyncSession,
    author: User,
) -> None:
    await make_post(session, author, slug="stl", title_ru="STL", body_md="## Разложение\nтекст")

    result = await TOOLS["get_article_section"].run(session, {"slug": "stl", "heading": "прогноз"})

    assert "«Разложение»" in result.content


async def test_a_missing_article_is_reported(session: AsyncSession) -> None:
    result = await TOOLS["get_article_section"].run(session, {"slug": "нет", "heading": "раздел"})

    assert "не найден" in result.content


# --- Разбор ошибки -------------------------------------------------------


async def test_the_error_class_is_named_even_without_material(session: AsyncSession) -> None:
    """Материала нет — модель объясняет причину сама, но класс ошибки назван."""
    result = await TOOLS["explain_error_from_materials"].run(session, {"traceback": TRACEBACK})

    assert "NameError" in result.content


async def test_material_about_the_error_is_found(
    session: AsyncSession,
    author: User,
) -> None:
    await make_post(
        session,
        author,
        slug="names",
        title_ru="NameError и область видимости",
        body_md="NameError возникает, когда имя не определено в текущей области видимости.",
    )

    result = await TOOLS["explain_error_from_materials"].run(session, {"traceback": TRACEBACK})

    assert "names" in result.content
    assert result.citations[0]["slug"] == "names"


async def test_an_empty_traceback_is_refused(session: AsyncSession) -> None:
    result = await TOOLS["explain_error_from_materials"].run(session, {"traceback": "  "})

    assert "нет ничего" in result.content


# --- Один источник для агента и для читателя -----------------------------


async def test_the_list_endpoint_filters_by_course(
    client: AsyncClient,
    catalogue: list[Exercise],
) -> None:
    response = await client.get(f"{API}/exercises", params={"course": "sql-basics"})

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == ["sql-groups"]


async def test_the_list_endpoint_keeps_the_reference_solution_inside(
    client: AsyncClient,
    catalogue: list[Exercise],
) -> None:
    response = await client.get(f"{API}/exercises")

    assert "solution" not in response.text
    assert "SELECT 1" not in response.text
