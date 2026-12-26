"""Издатель понарошку: страница, её текст, сайт с robots.txt и засеянные кандидаты."""

import asyncio
from datetime import UTC, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.models import NewsCandidate
from app.features.news.source_models import NewsFeed, NewsSource, NewsSourceTrust
from app.shared.enums import FeedKind, NewsCandidateState, SourceKind

NOW = datetime(2026, 9, 14, 12, 0, tzinfo=UTC)

PAGE = """<!doctype html><html><head>
<title>Introducing Claude Corps | Anthropic</title>
<meta property="article:published_time" content="2023-11-03T10:00:00Z">
</head><body>
<nav>Home Products Pricing</nav>
<article><h1>Introducing Claude Corps</h1>
<p>{body}</p></article>
<footer>All rights reserved</footer></body></html>
"""

BODY = (
    "We are launching Claude Corps, a national fellowship program for people "
    "early in their careers who are passionate about extending the benefits of "
    "artificial intelligence to public service. The program runs for two years "
    "and places fellows inside government agencies working on health, housing "
    "and veterans services across the United States of America this autumn."
)


class _Site(httpx.AsyncBaseTransport):
    """Сайт понарошку: отвечает по адресу и считает обращения."""

    def __init__(self, pages: dict[str, httpx.Response]) -> None:
        self._pages = pages
        self.hits: list[tuple[float, str]] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.hits.append((asyncio.get_running_loop().time(), path))
        return self._pages.get(path, httpx.Response(404))


async def _feed(session: AsyncSession) -> NewsFeed:
    """Издатель без ленты — тот, кого читают по карте сайта."""
    existing = await session.scalar(select(NewsFeed))
    if existing is not None:
        return existing

    source = NewsSource(
        domain="example.com",
        name="Example",
        kind=SourceKind.OFFICIAL,
        tier=1,
        org="Example",
        language="en",
        topics=["ai"],
        trust=NewsSourceTrust(authority=0.9),
    )
    feed = NewsFeed(
        source=source,
        kind=FeedKind.SITEMAP,
        url="https://example.com/sitemap.xml",
        path_prefix="/news",
    )
    session.add(feed)
    await session.flush()
    return feed


async def _seeded(session: AsyncSession, *, url: str) -> NewsCandidate:
    """Кандидат без лида — такой, каким его оставляет карта сайта."""
    feed = await _feed(session)
    candidate = NewsCandidate(
        feed_id=feed.id,
        source_id=feed.source_id,
        url=url,
        url_hash=f"{abs(hash(url)):064d}"[:64],
        # Заголовок из адреса: в карте сайта другого нет.
        title="claude corps",
        summary=None,
        language="en",
        published_at=NOW,
        first_seen_at=NOW,
        text_hash=f"{abs(hash(url)) + 1:064d}"[:64],
        state=NewsCandidateState.NEW,
    )
    session.add(candidate)
    await session.flush()
    return candidate
