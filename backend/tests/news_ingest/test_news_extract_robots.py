"""Чтение чужих страниц: разбор страницы и правила издателя из robots.txt."""

from datetime import UTC, datetime

import httpx

from app.features.news.extract import MIN_BODY, read
from app.features.news.robots import DEFAULT_DELAY, MAX_DELAY, Robots
from tests.news_ingest.ingest_fakes import BODY, PAGE, _Site


def test_the_page_gives_up_its_title_date_and_text() -> None:
    """Ради этого шаг и существует: у находки появляется настоящий заголовок."""
    article = read(PAGE.format(body=BODY))

    assert article.title == "Introducing Claude Corps"
    assert article.published_at == datetime(2023, 11, 3, tzinfo=UTC)
    assert not article.empty
    assert "fellowship program" in article.body
    assert "All rights reserved" not in article.body, "подвал — не статья"
    assert "Pricing" not in article.body, "меню — тоже"


def test_a_page_without_text_is_not_an_article() -> None:
    """Страница-приложение отдаёт каркас; принять его за статью нельзя."""
    article = read(PAGE.format(body="Loading…"))
    assert article.empty
    assert len(article.body) < MIN_BODY


def test_broken_markup_does_not_raise() -> None:
    assert read("<<<not html").empty


async def test_a_closed_robots_closes_the_whole_site() -> None:
    """Так это описано в RFC 9309: закрытый файл — закрытый сайт."""
    site = _Site({"/robots.txt": httpx.Response(401)})
    async with httpx.AsyncClient(transport=site) as client:
        assert not await Robots(client).allowed("https://example.com/news/a")


async def test_a_missing_robots_is_not_a_prohibition() -> None:
    """Отсутствие правил не означает запрета — так поступают все краулеры."""
    site = _Site({})
    async with httpx.AsyncClient(transport=site) as client:
        assert await Robots(client).allowed("https://example.com/news/a")


async def test_a_forbidden_section_is_not_read() -> None:
    rules = "User-agent: *\nDisallow: /private/\n"
    site = _Site({"/robots.txt": httpx.Response(200, text=rules)})
    async with httpx.AsyncClient(transport=site) as client:
        robots = Robots(client)
        assert await robots.allowed("https://example.com/news/a")
        assert not await robots.allowed("https://example.com/private/a")


async def test_a_rule_written_for_us_applies_to_us() -> None:
    """Имя в заголовке и имя в правилах обязаны совпадать."""
    rules = "User-agent: shakhbanov-news\nDisallow: /\n\nUser-agent: *\nAllow: /\n"
    site = _Site({"/robots.txt": httpx.Response(200, text=rules)})
    async with httpx.AsyncClient(transport=site) as client:
        assert not await Robots(client).allowed("https://example.com/news/a")


async def test_rules_are_fetched_once_per_host() -> None:
    """Иначе на каждую страницу приходилось бы два запроса вместо одного."""
    site = _Site({"/robots.txt": httpx.Response(200, text="User-agent: *\nAllow: /\n")})
    async with httpx.AsyncClient(transport=site) as client:
        robots = Robots(client)
        for index in range(5):
            await robots.allowed(f"https://example.com/news/{index}")

    assert [path for _, path in site.hits] == ["/robots.txt"]


async def test_an_unreasonable_crawl_delay_is_capped() -> None:
    """`Crawl-delay: 3600` встречается, и читать сайт сутками мы не станем."""
    rules = "User-agent: *\nCrawl-delay: 3600\n"
    site = _Site({"/robots.txt": httpx.Response(200, text=rules)})
    async with httpx.AsyncClient(transport=site) as client:
        robots = Robots(client)
        await robots.allowed("https://example.com/a")
        assert robots._cache["https://example.com"].delay == MAX_DELAY


async def test_the_default_pause_applies_without_a_rule() -> None:
    site = _Site({})
    async with httpx.AsyncClient(transport=site) as client:
        robots = Robots(client)
        await robots.allowed("https://example.com/a")
        assert robots._cache["https://example.com"].delay == DEFAULT_DELAY
