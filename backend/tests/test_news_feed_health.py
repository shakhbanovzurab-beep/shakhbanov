"""Здоровье лент: отключение сломанной ленты не проходит молча.

15 сентября ленты Google и DeepMind двенадцать раз подряд не ответили и были
отключены по правилу сломанной ленты. Отказ был временным, но месяц два
главных первоисточника молчали, и этого не заметил никто.
"""

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news import service as news_service
from app.features.news.service import Discovery
from app.features.news.source_models import NewsFeed, NewsSource, NewsSourceTrust
from app.shared.enums import FeedKind, SourceKind


class _Failing(httpx.AsyncBaseTransport):
    """Лента, которая не отвечает."""

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(503)


async def _feed(session: AsyncSession, failures: int) -> NewsFeed:
    source = NewsSource(
        domain="example.com",
        name="Example",
        kind=SourceKind.MEDIA,
        tier=1,
        org="Example",
        language="en",
        topics=["ai"],
        trust=NewsSourceTrust(authority=0.9),
    )
    feed = NewsFeed(
        source=source,
        kind=FeedKind.RSS,
        url="https://example.com/feed",
        failure_streak=failures,
    )
    session.add(feed)
    await session.flush()
    return feed


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    box: list[str] = []

    async def _deliver(text: str) -> None:
        box.append(text)

    monkeypatch.setattr(news_service, "deliver", _deliver)
    return box


async def test_switching_a_feed_off_tells_the_human(
    session: AsyncSession,
    sent: list[str],
) -> None:
    feed = await _feed(session, failures=11)

    async with httpx.AsyncClient(transport=_Failing()) as client:
        await Discovery(session, client).run()

    assert not feed.enabled
    assert len(sent) == 1
    assert "Example" in sent[0]
    assert "https://example.com/feed" in sent[0]


async def test_an_ordinary_failure_wakes_nobody(
    session: AsyncSession,
    sent: list[str],
) -> None:
    """Одиночный отказ ленты — повод отложить опрос, а не будить человека."""
    feed = await _feed(session, failures=0)

    async with httpx.AsyncClient(transport=_Failing()) as client:
        await Discovery(session, client).run()

    assert feed.enabled
    assert sent == []
