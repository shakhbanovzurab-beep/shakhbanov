"""Агент Leo: инструменты поиска и чтения, разбор аргументов."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.blog_tools import ReadArticleTool, SearchBlogTool, build_toolbox
from app.features.leo.llm_wire import parse_arguments
from app.models import Category, User
from app.shared.enums import Locale, PostStatus
from tests.conftest import make_post


async def test_search_finds_post_by_title(
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    await make_post(session, author, slug="svd", title_ru="SVD на пальцах", category=category)
    tool = SearchBlogTool(Locale.RU)

    result = await tool.run(session, {"query": "SVD"})

    assert "SVD на пальцах" in result.content
    assert "slug=svd" in result.content
    assert result.citations[0]["slug"] == "svd"


async def test_search_reports_no_matches(session: AsyncSession) -> None:
    result = await SearchBlogTool(Locale.RU).run(session, {"query": "квантовая телепортация"})

    assert "ничего не найдено" in result.content
    assert result.citations == []


async def test_search_rejects_empty_query(session: AsyncSession) -> None:
    result = await SearchBlogTool(Locale.RU).run(session, {"query": "   "})

    assert "Пустой запрос" in result.content


async def test_search_honours_limit(session: AsyncSession, author: User) -> None:
    for index in range(6):
        await make_post(session, author, slug=f"stat-{index}", title_ru=f"Статистика {index}")

    result = await SearchBlogTool(Locale.RU).run(session, {"query": "Статистика", "limit": 2})

    assert result.content.count("slug=") == 2


async def test_search_reaches_article_body(session: AsyncSession, author: User) -> None:
    """Приёмка первого этапа: материал находится по тексту, а не по заголовку.

    Ни заголовок, ни лид слов запроса не содержат. Прежний ILIKE смотрел
    только в них и на «машинное обучение» не возвращал ничего.
    """
    await make_post(
        session,
        author,
        slug="svd",
        title_ru="SVD на пальцах",
        body_md="# SVD\n\nМашинное обучение опирается на матричные разложения.",
    )

    result = await SearchBlogTool(Locale.RU).run(session, {"query": "машинное обучение"})

    assert "SVD на пальцах" in result.content
    assert result.citations[0]["slug"] == "svd"


async def test_search_matches_word_forms(session: AsyncSession, author: User) -> None:
    """Морфология достаётся инструменту вместе со словарём PostgreSQL."""
    await make_post(
        session,
        author,
        slug="seasonality",
        title_ru="Сезонность, которой нет",
        body_md="# Сезонность\n\nЛожные периодичности в рядах продаж.",
    )

    result = await SearchBlogTool(Locale.RU).run(session, {"query": "периодичность"})

    assert "Сезонность, которой нет" in result.content


async def test_search_hides_drafts_from_leo(session: AsyncSession, author: User) -> None:
    """Черновик не должен попасть в ответ читателю.

    Старый запрос инструмента статус не проверял вовсе и выдавал агенту
    неопубликованный материал.
    """
    await make_post(
        session,
        author,
        slug="draft",
        title_ru="Секретная статистика",
        status=PostStatus.DRAFT,
    )

    result = await SearchBlogTool(Locale.RU).run(session, {"query": "статистика"})

    assert "ничего не найдено" in result.content
    assert result.citations == []


async def test_read_article_returns_body(session: AsyncSession, author: User) -> None:
    await make_post(
        session,
        author,
        slug="stl",
        title_ru="Сезонность",
        body_md="# Сезонность\n\nSTL раскладывает ряд на тренд и остаток.",
    )

    result = await ReadArticleTool(Locale.RU).run(session, {"slug": "stl"})

    assert "STL раскладывает ряд" in result.content
    assert result.citations[0]["slug"] == "stl"


async def test_read_article_refuses_unknown_slug(session: AsyncSession) -> None:
    result = await ReadArticleTool(Locale.RU).run(session, {"slug": "нет-такого"})

    assert "не найден" in result.content
    assert result.citations == []


async def test_read_article_hides_drafts(session: AsyncSession, author: User) -> None:
    await make_post(
        session,
        author,
        slug="secret",
        title_ru="Черновик",
        status=PostStatus.DRAFT,
    )

    result = await ReadArticleTool(Locale.RU).run(session, {"slug": "secret"})

    assert "не найден" in result.content


async def test_toolbox_exposes_expected_tools(session: AsyncSession) -> None:
    toolbox = build_toolbox(Locale.RU, None)

    assert set(toolbox) == {"search_blog", "read_article", "list_series", "recommend_next"}


async def test_tool_schema_is_well_formed(session: AsyncSession) -> None:
    schema = SearchBlogTool(Locale.RU).schema()

    assert schema["type"] == "function"
    assert schema["function"]["name"] == "search_blog"
    assert "query" in schema["function"]["parameters"]["properties"]


# --- Разбор аргументов ---


def test_parses_json_string_arguments() -> None:
    assert parse_arguments('{"query": "STL"}') == {"query": "STL"}


def test_parses_dict_arguments() -> None:
    assert parse_arguments({"query": "STL"}) == {"query": "STL"}


def test_broken_json_yields_empty_arguments() -> None:
    assert parse_arguments("{не json") == {}
    assert parse_arguments(None) == {}
    assert parse_arguments("[1, 2]") == {}
