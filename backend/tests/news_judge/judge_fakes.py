"""Мир понарошку для оценки: страницы издателей, ответ модели, источники и события."""

import json
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.models import NewsCandidate, NewsEvent, NewsEventMember
from app.features.news.source_models import NewsFeed, NewsSource, NewsSourceTrust
from app.shared.enums import FeedKind, NewsEventState, SourceKind

# Отсчёт от текущего часа, а не от календарной даты. Оценка читает события в
# окне от настоящего `now()`, поэтому зашитое сюда число дней превращает тест в
# бомбу замедленного действия: он проходит в неделю, когда написан, и падает,
# когда реальное время уходит за окно. Час срезается, чтобы прогон оставался
# воспроизводимым внутри себя.
NOW = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)

PAGE = """<!doctype html><html><head><title>{title}</title></head><body>
<article><h1>{title}</h1><p>{body}</p></article></body></html>"""

BODY = (
    "Anthropic today released Claude Opus 5, its most capable model. The model "
    "is available in the API and on claude.ai from today, supports a two "
    "million token context window and costs five dollars per million input "
    "tokens. On SWE-bench Verified it scores 82.1 percent, the company said in "
    "a blog post published this morning in San Francisco."
)


def _page(title: str, body: str = BODY) -> httpx.Response:
    """Страница издателя понарошку."""
    return httpx.Response(200, text=PAGE.format(title=title, body=body))


class _World(httpx.AsyncBaseTransport):
    """Чужой интернет и модель понарошку в одном месте."""

    def __init__(self, pages: dict[str, httpx.Response], answer: dict[str, Any]) -> None:
        self._pages = pages
        self._answer = answer
        self.asked: list[dict[str, Any]] = []
        self.fetched: list[str] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.host == "openrouter.ai":
            self.asked.append(json.loads(request.content))
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": json.dumps(self._answer, ensure_ascii=False)}},
                    ],
                },
            )
        self.fetched.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return self._pages.get(request.url.path, httpx.Response(404))


def _answer(**changes: object) -> dict[str, Any]:
    """Ответ дешёвой модели с осмысленными значениями по умолчанию."""
    base: dict[str, Any] = {
        "kind": "launch",
        "gist": "Anthropic выпустила Claude Opus 5.",
        "actors": ["Anthropic"],
        "subjects": ["Claude Opus 5"],
        "event_date": None,
        "impact": 0.9,
        "new_facts": ["Модель выпущена", "Контекст 2 млн токенов", "Цена $5 за млн"],
    }
    return base | changes


async def _source(
    session: AsyncSession,
    *,
    domain: str,
    org: str,
    tier: int = 2,
    kind: SourceKind = SourceKind.MEDIA,
    authority: float = 0.8,
) -> NewsFeed:
    """Источник с лентой."""
    source = NewsSource(
        domain=domain,
        name=org,
        kind=kind,
        tier=tier,
        org=org,
        language="en",
        topics=["ai"],
        trust=NewsSourceTrust(authority=authority),
    )
    feed = NewsFeed(source=source, kind=FeedKind.RSS, url=f"https://{domain}/feed")
    session.add(feed)
    await session.flush()
    return feed


async def _event(
    session: AsyncSession,
    *,
    members: list[tuple[NewsFeed, str]],
    orgs: int = 1,
    official: bool = False,
    tier: int = 2,
    at: datetime = NOW,
    seen: datetime | None = None,
) -> NewsEvent:
    """Событие с участниками, как его оставляет сборка."""
    event = NewsEvent(
        title="Anthropic releases Claude Opus 5",
        topic="llm",
        state=NewsEventState.TRACKING,
        event_at=at,
        first_seen_at=seen or at,
        independent_orgs=orgs,
        best_tier=tier,
        has_official=official,
        names=["anthropic", "claude"],
        centroid=None,
        members_count=len(members),
    )
    for index, (feed, path) in enumerate(members):
        event.members.append(
            NewsEventMember(
                role="primary" if index == 0 else "corroborating",
                candidate=NewsCandidate(
                    feed_id=feed.id,
                    source_id=feed.source_id,
                    url=f"https://{feed.source.domain}{path}",
                    url_hash=f"{abs(hash(feed.source.domain + path)):064d}"[:64],
                    title="Anthropic releases Claude Opus 5",
                    summary="The model is available today.",
                    first_seen_at=seen or at,
                    published_at=at,
                    text_hash=f"{abs(hash(path)):064d}"[:64],
                ),
            ),
        )
    session.add(event)
    await session.flush()
    return event
