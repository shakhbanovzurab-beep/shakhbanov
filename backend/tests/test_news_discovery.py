"""Обнаружение новостей: выход наружу, разбор лент и складывание найденного."""

from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.discovery import (
    MAX_ITEMS,
    FeedItem,
    Poll,
    backoff,
    parse,
    parse_sitemap,
    poll,
)
from app.features.news.fetch import BlockedError, FetchError, fetch
from app.features.news.models import NewsCandidate
from app.features.news.repository import NewsRepository
from app.features.news.service import Discovery
from app.features.news.source_models import NewsFeed, NewsSource, NewsSourceTrust
from app.features.users.models import User
from app.shared.enums import FeedKind, SourceKind
from tests.conftest import as_user

NOW = datetime(2026, 9, 14, 12, 0, tzinfo=UTC)

RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel>
  <title>Example AI</title>
  <item>
    <title>Anthropic ships Opus 5</title>
    <link>https://example.com/news/opus-5?utm_source=rss</link>
    <description>&lt;p&gt;The model is &lt;b&gt;available&lt;/b&gt; today.&lt;/p&gt;</description>
    <pubDate>Sun, 14 Sep 2026 09:00:00 GMT</pubDate>
  </item>
  <item>
    <title>A second story</title>
    <link>https://example.com/news/second</link>
  </item>
  <item>
    <title>Broken entry without a link</title>
  </item>
</channel></rss>
"""

SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://example.com/news/opus-5</loc><lastmod>2026-09-13T10:00:00.000Z</lastmod></url>
  <url><loc>https://example.com/pricing</loc><lastmod>2026-09-13T10:00:00.000Z</lastmod></url>
  <url><loc>https://example.com/news/ancient</loc><lastmod>2024-01-01T00:00:00Z</lastmod></url>
  <url><loc>https://example.com/news/undated</loc></url>
</urlset>
"""


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/admin",
        "http://localhost/",
        "http://[::1]/",
        "http://10.1.2.3/",
        "http://192.168.0.1/",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
        "gopher://example.com/",
        "https:///no-host",
    ],
)
async def test_the_way_out_is_closed_to_our_own_network(url: str) -> None:
    """Адрес из чужой ленты не должен уметь увести запрос внутрь периметра.

    Это главная проверка модуля. За внутренним адресом стоят Postgres, Redis и
    метаданные облака, а ответ вернулся бы в конвейер как содержимое новости.
    """
    async with httpx.AsyncClient() as client:
        with pytest.raises(FetchError):
            await fetch(url, client=client)


async def test_a_blocked_address_is_told_apart_from_a_network_failure() -> None:
    """Запрещённый адрес повторять бессмысленно, сетевой сбой — осмысленно."""
    async with httpx.AsyncClient() as client:
        with pytest.raises(BlockedError):
            await fetch("http://127.0.0.1/", client=client)


def test_rss_entries_become_candidates() -> None:
    items = parse(RSS.encode())
    assert len(items) == 2, "запись без адреса не кандидат"

    first = items[0]
    assert first.url == "https://example.com/news/opus-5", "метка кампании снята"
    assert first.title == "Anthropic ships Opus 5"
    assert first.summary == "The model is available today.", "разметка снята у входа"
    assert first.published_at == datetime(2026, 9, 14, 9, 0, tzinfo=UTC)
    assert items[1].summary is None


def test_a_broken_feed_yields_nothing_instead_of_raising() -> None:
    """Чужая лента бывает не лентой. Это не повод ронять прогон."""
    assert parse(b"<html><body>404</body></html>") == []
    assert parse(b"") == []


def test_sitemap_is_filtered_by_section_and_date() -> None:
    """Карта сайта перечисляет сайт целиком — берём раздел и свежее."""
    items = parse_sitemap(SITEMAP.encode(), "/news", NOW)
    assert [item.url for item in items] == ["https://example.com/news/opus-5"]
    assert items[0].title == "opus 5", "заголовка в карте нет, он черновой"


def test_sitemap_without_a_section_takes_everything_fresh() -> None:
    items = parse_sitemap(SITEMAP.encode(), None, NOW)
    assert len(items) == 2


def test_sitemap_that_is_not_xml_yields_nothing() -> None:
    assert parse_sitemap(b"<<<not xml", None, NOW) == []


def test_head_of_the_feed_is_enough() -> None:
    """Ленты с историей за год существуют; нас интересует голова."""
    entries = "".join(
        f"<item><title>Story {index}</title><link>https://e.com/{index}</link></item>"
        for index in range(MAX_ITEMS * 2)
    )
    feed = f"<rss version='2.0'><channel>{entries}</channel></rss>".encode()
    assert len(parse(feed)) == MAX_ITEMS


def test_backoff_grows_and_stops_growing() -> None:
    assert backoff(0, 900) == timedelta(seconds=900)
    assert backoff(2, 900) == timedelta(seconds=3600)
    assert backoff(40, 900) == timedelta(hours=24), "мёртвая лента не ждёт вечность"


class _Transport(httpx.AsyncBaseTransport):
    """Чужая сторона понарошку: отвечает заранее заданным."""

    def __init__(self, response: httpx.Response) -> None:
        self._response = response
        self.seen: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request)
        return self._response


async def test_conditional_request_carries_what_the_source_said_last_time() -> None:
    """Без этого двести лент — это десятки тысяч полных загрузок в сутки."""
    transport = _Transport(httpx.Response(304))
    async with httpx.AsyncClient(transport=transport) as client:
        result = await poll(
            "https://example.com/feed",
            client=client,
            etag='W/"abc"',
            modified="Sun, 14 Sep 2026 09:00:00 GMT",
        )

    sent = transport.seen[0]
    assert sent.headers["if-none-match"] == 'W/"abc"'
    assert sent.headers["if-modified-since"] == "Sun, 14 Sep 2026 09:00:00 GMT"
    assert sent.headers["host"] == "example.com", "имя едет в Host, адрес — в соединение"
    assert result.unchanged
    assert result.ok
    assert not result.items


async def test_a_refusal_is_reported_not_raised() -> None:
    """Одна упавшая лента из двух сотен — обычный день, а не сбой прогона."""
    async with httpx.AsyncClient(transport=_Transport(httpx.Response(503))) as client:
        result = await poll("https://example.com/feed", client=client)
    assert not result.ok
    assert "503" in (result.error or "")


async def _seeded(session: AsyncSession) -> NewsFeed:
    """Источник с одной лентой."""
    source = NewsSource(
        domain="example.com",
        name="Example",
        kind=SourceKind.MEDIA,
        tier=2,
        org="Example",
        language="en",
        topics=["ai"],
        trust=NewsSourceTrust(authority=0.8),
    )
    feed = NewsFeed(source=source, kind=FeedKind.RSS, url="https://example.com/feed")
    session.add(feed)
    await session.flush()
    return feed


async def test_the_same_story_is_stored_once(session: AsyncSession) -> None:
    """Лента отдаёт голову целиком на каждом опросе — повторы это норма."""
    feed = await _seeded(session)
    repo = NewsRepository(session)
    items = parse(RSS.encode())

    assert await repo.store(feed, items) == 2
    assert await repo.store(feed, items) == 0, "второй опрос не заводит копии"

    total = await session.scalar(select(func.count()).select_from(NewsCandidate))
    assert total == 2


async def test_one_story_twice_in_one_batch_is_stored_once(session: AsyncSession) -> None:
    """PostgreSQL не разрешает задеть строку дважды в одном INSERT."""
    feed = await _seeded(session)
    twice = [
        FeedItem("https://example.com/a", "Story", None, NOW),
        FeedItem("https://example.com/a?utm_source=x", "Story", None, NOW),
    ]
    assert await NewsRepository(session).store(feed, twice) == 1


async def test_a_failed_poll_keeps_the_old_conditional_headers(session: AsyncSession) -> None:
    """Записав ETag после ошибки, мы перестали бы получать тело вовсе."""
    feed = await _seeded(session)
    feed.etag = 'W/"known"'
    repo = NewsRepository(session)

    await repo.save_poll(feed, Poll([], None, None, unchanged=False, error="ответ 503"), NOW)

    assert feed.etag == 'W/"known"'
    assert feed.failure_streak == 1
    assert feed.last_polled_at == NOW


async def test_a_feed_that_keeps_failing_is_switched_off(session: AsyncSession) -> None:
    feed = await _seeded(session)
    repo = NewsRepository(session)
    failure = Poll([], None, None, unchanged=False, error="боль")

    for _ in range(12):
        await repo.save_poll(feed, failure, NOW)

    assert not feed.enabled, "сломанная лента не занимает очередь"
    assert feed.last_error == "боль", "причина остаётся видимой"


async def test_a_successful_poll_clears_the_failures(session: AsyncSession) -> None:
    feed = await _seeded(session)
    feed.failure_streak = 3
    await NewsRepository(session).save_poll(
        feed,
        Poll([], 'W/"new"', None, unchanged=False),
        NOW,
    )
    assert feed.failure_streak == 0
    assert feed.etag == 'W/"new"'


async def test_only_feeds_whose_time_has_come_are_polled(session: AsyncSession) -> None:
    feed = await _seeded(session)
    repo = NewsRepository(session)

    assert await repo.due_feeds(now=NOW) == [feed], "неопрошенная лента всегда готова"

    feed.last_polled_at = NOW - timedelta(seconds=60)
    feed.poll_interval_s = 900
    await session.flush()
    assert await repo.due_feeds(now=NOW) == []

    feed.last_polled_at = NOW - timedelta(seconds=1000)
    await session.flush()
    assert await repo.due_feeds(now=NOW) == [feed]


async def test_a_disabled_feed_is_never_polled(session: AsyncSession) -> None:
    feed = await _seeded(session)
    feed.enabled = False
    await session.flush()
    assert await NewsRepository(session).due_feeds(now=NOW) == []


async def test_a_run_polls_stores_and_leaves_a_trace(session: AsyncSession) -> None:
    """Прогон целиком: по следу видно, что машина работает."""
    await _seeded(session)
    response = httpx.Response(200, content=RSS.encode(), headers={"etag": 'W/"1"'})
    async with httpx.AsyncClient(transport=_Transport(response)) as client:
        report = await Discovery(session, client).run()

    assert report.feeds == 1
    assert report.items == 2
    assert report.fresh == 2
    assert report.failed == 0

    stored = await session.scalar(select(func.count()).select_from(NewsCandidate))
    assert stored == 2


async def test_a_run_with_nothing_due_does_not_go_out(session: AsyncSession) -> None:
    report = await Discovery(session).run()
    assert report.feeds == 0


async def test_the_status_page_shows_what_the_machine_sees(
    session: AsyncSession,
    client: AsyncClient,
    editor: User,
) -> None:
    """Этап наблюдения бессмыслен, если на поток нечем смотреть."""
    feed = await _seeded(session)
    await NewsRepository(session).store(feed, parse(RSS.encode()))
    await session.flush()

    response = await client.get("/api/v1/admin/news/status", headers=as_user(editor))

    assert response.status_code == HTTPStatus.OK
    body = response.json()
    assert body["sources"] == 1
    assert body["feeds"] == 1
    assert body["candidates_24h"] == 2
    assert body["by_topic"]["ai"] == 1, "тема считается на лету, а не хранится"
    assert body["events_24h"] == 0, "сборка — отдельный шаг, обнаружение её не делает"
    assert body["drafts_24h"] == 0, "письмо — тоже отдельный шаг"
    assert body["published_24h"] == 0, "и выпуск тоже"
    assert body["by_topic"]["—"] == 1, "не наше тоже видно, иначе отсев не проверить"


async def test_the_stream_is_readable_with_topic_and_freshness(
    session: AsyncSession,
    client: AsyncClient,
    editor: User,
) -> None:
    feed = await _seeded(session)
    await NewsRepository(session).store(feed, parse(RSS.encode()))
    await session.flush()

    response = await client.get("/api/v1/admin/news/candidates", headers=as_user(editor))

    assert response.status_code == HTTPStatus.OK
    rows = response.json()
    assert len(rows) == 2
    assert {row["topic"] for row in rows} == {"ai", None}

    lead = min(rows, key=lambda row: row["topic"] is None)
    assert lead["org"] == "Example"
    assert lead["tier"] == 2
    assert 0.0 <= lead["freshness"] <= 1.0


async def test_the_registry_is_not_public(client: AsyncClient) -> None:
    """Сырой поток находок — не материал для читателя."""
    for path in ("status", "sources", "feeds", "candidates", "events", "drafts", "publications"):
        response = await client.get(f"/api/v1/admin/news/{path}")
        assert response.status_code == HTTPStatus.UNAUTHORIZED, path


async def test_an_author_cannot_see_the_registry(client: AsyncClient, author: User) -> None:
    """Реестр — редакционное решение, и смотрит на него редакция."""
    response = await client.get("/api/v1/admin/news/sources", headers=as_user(author))
    assert response.status_code == HTTPStatus.FORBIDDEN
