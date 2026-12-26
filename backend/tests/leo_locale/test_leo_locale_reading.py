"""Языковая изоляция: чтение, раздел, поиск и ссылки — только своя версия."""

import re

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.catalogue import cite, only_visible, visible
from app.features.posts.models import Post
from app.models import Category, User
from app.shared.enums import Locale
from tests.leo_locale.conftest import EN_CONTENT, EN_TOOLS, RU_CONTENT, RU_TOOLS, make_english_only

CYRILLIC = re.compile(r"[А-Яа-яЁё]")


async def test_reading_keeps_the_reader_in_his_own_version(
    session: AsyncSession,
    bilingual: Post,
    category: Category,
) -> None:
    """Каждый читает свою версию, а не ту, чей слаг назвала модель."""
    ru = await RU_TOOLS["read_article"].run(session, {"slug": "ponyatie-vektora"})
    en = await EN_TOOLS["read_article"].run(session, {"slug": "ponyatie-vektora-en"})

    assert "Понятие вектора" in ru.content
    assert "What is a vector" in en.content
    # Источник под ответом — адрес языковой версии: русский опознаватель в
    # английском маршруте отдаёт 404.
    assert ru.citations == [
        {"slug": "ponyatie-vektora", "title": "Понятие вектора", "meta": category.name_ru},
    ]
    # И раздел на языке читателя: русское название рубрики в английском
    # ответе — тот же самый чужой язык, только в другом поле.
    assert en.citations == [
        {"slug": "ponyatie-vektora-en", "title": "What is a vector", "meta": category.name_en},
    ]


async def test_english_reader_does_not_get_the_russian_text(
    session: AsyncSession,
    russian_only: Post,
) -> None:
    """Материала без английской версии для английского читателя нет.

    Раньше здесь стоял откат на русский перевод: английский читатель получал
    русский текст целиком и цитировал его как содержание блога.
    """
    result = await EN_TOOLS["read_article"].run(
        session, {"slug": "lebon-psihologiya-narodov-i-mass"}
    )

    assert "Лебон" not in result.content
    # Отказ — по-английски: английскому читателю не уходит ни русский текст
    # статьи, ни русская фраза о том, что её нет.
    assert "was not found" in result.content
    assert not CYRILLIC.search(result.content + result.summary)
    assert result.citations == []


async def test_russian_reader_does_not_see_english_only_material(
    session: AsyncSession,
    author: User,
) -> None:
    """Английский материал не открывается ни своим адресом, ни опознавателем."""
    await make_english_only(session, author, slug="two-tower-recsys", title="Two-tower RecSys")

    by_english_slug = await RU_TOOLS["read_article"].run(session, {"slug": "two-tower-recsys-en"})
    by_identifier = await RU_TOOLS["read_article"].run(session, {"slug": "two-tower-recsys"})

    assert "Two-tower" not in by_english_slug.content
    assert "Two-tower" not in by_identifier.content
    assert by_english_slug.citations == by_identifier.citations == []


async def test_section_is_read_from_the_reader_version(
    session: AsyncSession,
    russian_only: Post,
) -> None:
    """Раздел читается там же, где и статья: в версии читателя."""
    ru = await RU_CONTENT["get_article_section"].run(
        session,
        {"slug": "lebon-psihologiya-narodov-i-mass", "heading": "раздел"},
    )
    en = await EN_CONTENT["get_article_section"].run(
        session,
        {"slug": "lebon-psihologiya-narodov-i-mass", "heading": "раздел"},
    )

    assert "Ещё текст" in ru.content
    assert "was not found" in en.content
    assert not CYRILLIC.search(en.content + en.summary)
    assert en.citations == []


async def test_search_finds_nothing_across_the_language_border(
    session: AsyncSession,
    russian_only: Post,
) -> None:
    """Поиск английского читателя не достаёт русские материалы."""
    ru = await RU_TOOLS["search_blog"].run(session, {"query": "Лебон"})
    en = await EN_TOOLS["search_blog"].run(session, {"query": "Лебон"})

    assert "Лебон" in ru.content
    assert "Nothing in the blog matches" in en.content
    assert en.citations == []


def test_gate_keeps_only_the_reader_version() -> None:
    """Отсев выдачи: карточка чужого языка не проходит дальше границы."""

    class Item:
        def __init__(self, locale: Locale) -> None:
            self.post = type("Card", (), {"locale": locale})()

    items = [Item(Locale.RU), Item(Locale.EN), Item(Locale.RU)]

    assert len(only_visible(items, Locale.RU)) == 2
    assert len(only_visible(items, Locale.EN)) == 1


async def test_visible_and_cite_speak_the_version_address(
    session: AsyncSession,
    bilingual: Post,
) -> None:
    """`visible` не откатывается на другой язык, `cite` берёт адрес версии."""
    english = visible(bilingual, Locale.EN)

    assert english is not None
    assert cite(english, "Statistics") == {
        "slug": "ponyatie-vektora-en",
        "title": "What is a vector",
        "meta": "Statistics",
    }
