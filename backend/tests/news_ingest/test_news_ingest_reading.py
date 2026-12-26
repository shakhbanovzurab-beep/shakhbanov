"""Чтение чужих страниц: что читается, что пропускается и что записывается."""

from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.ingest import Ingestor
from app.features.news.models import NewsCandidate
from app.shared.enums import NewsCandidateState
from tests.news_ingest.ingest_fakes import BODY, PAGE, _seeded, _Site


async def test_reading_replaces_the_draft_title_and_the_wrong_date(
    session: AsyncSession,
) -> None:
    """Дата в карте сайта — время правки, а не публикации.

    Без чтения страницы анонс 2023 года вышел бы новостью дня: именно так
    выглядел живой поток Anthropic.
    """
    candidate = await _seeded(session, url="https://example.com/news/claude-corps")
    site = _Site(
        {
            "/robots.txt": httpx.Response(200, text="User-agent: *\nAllow: /\n"),
            "/news/claude-corps": httpx.Response(200, text=PAGE.format(body=BODY)),
        },
    )

    async with httpx.AsyncClient(transport=site) as client:
        report = await Ingestor(session, client).run()

    assert report.read == 1
    assert report.redated == 1
    assert candidate.title == "Introducing Claude Corps"
    assert candidate.summary is not None
    assert candidate.published_at == datetime(2023, 11, 3, tzinfo=UTC)
    assert candidate.state is NewsCandidateState.FETCHED


async def test_a_page_closed_by_robots_is_not_fetched(session: AsyncSession) -> None:
    """Запрет издателя проверяется до загрузки, а не после."""
    candidate = await _seeded(session, url="https://example.com/news/secret")
    site = _Site({"/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /\n")})

    async with httpx.AsyncClient(transport=site) as client:
        report = await Ingestor(session, client).run()

    assert report.blocked == 1
    assert candidate.state is NewsCandidateState.FAILED
    assert candidate.reject_reason == "robots"
    assert [path for _, path in site.hits] == ["/robots.txt"], "страницу не трогали"


async def test_a_refusal_is_recorded_as_a_failure_not_a_verdict(
    session: AsyncSession,
) -> None:
    """Сбой сети — не редакционное решение, и путать их нельзя."""
    candidate = await _seeded(session, url="https://example.com/news/gone")
    site = _Site({"/robots.txt": httpx.Response(200, text="User-agent: *\nAllow: /\n")})

    async with httpx.AsyncClient(transport=site) as client:
        report = await Ingestor(session, client).run()

    assert report.failed == 1
    assert candidate.state is NewsCandidateState.FAILED
    assert candidate.reject_reason == "http_404"


async def test_candidates_with_a_lead_are_left_alone(session: AsyncSession) -> None:
    """У ленты лид уже есть; тревожить чужой сервер ради него незачем."""
    candidate = await _seeded(session, url="https://example.com/news/a")
    candidate.summary = "Уже прислано лентой."
    await session.flush()

    site = _Site({})
    async with httpx.AsyncClient(transport=site) as client:
        report = await Ingestor(session, client).run()

    assert report.seen == 0
    assert site.hits == []


async def test_only_new_candidates_are_read(session: AsyncSession) -> None:
    """Прочитанное не перечитывается на каждом прогоне."""
    candidate = await _seeded(session, url="https://example.com/news/a")
    candidate.state = NewsCandidateState.FETCHED
    await session.flush()

    async with httpx.AsyncClient(transport=_Site({})) as client:
        assert (await Ingestor(session, client).run()).seen == 0


@pytest.mark.parametrize("state", [NewsCandidateState.FILTERED, NewsCandidateState.CLUSTERED])
async def test_decided_candidates_are_not_read(
    session: AsyncSession,
    state: NewsCandidateState,
) -> None:
    candidate = await _seeded(session, url=f"https://example.com/news/{state.value}")
    candidate.state = state
    await session.flush()

    async with httpx.AsyncClient(transport=_Site({})) as client:
        assert (await Ingestor(session, client).run()).seen == 0

    stored = await session.scalar(
        select(NewsCandidate).where(NewsCandidate.id == candidate.id),
    )
    assert stored is not None
    assert stored.state is state
