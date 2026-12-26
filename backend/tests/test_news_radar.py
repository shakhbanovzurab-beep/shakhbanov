"""Поисковый радар: от модели берутся только адреса, источник решает реестр."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.news.limits import budget
from app.features.news.models import NewsCandidate, NewsRun
from app.features.news.radar import (
    STAGE,
    Radar,
    RadarAnswer,
    RadarEvent,
    looks_like_article,
    source_for,
    sort_urls,
)
from app.features.news.report import collect
from app.features.news.source_models import NewsSource, NewsSourceTrust
from app.shared.enums import NewsCandidateState, SourceKind


@pytest.fixture(autouse=True)
def _key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ключ провайдера: без него клиент отказывает до всякого запроса."""
    monkeypatch.setattr(settings, "openrouter_api_key", SecretStr("test-key"))


def _source(domain: str, tier: int = 1) -> NewsSource:
    return NewsSource(
        domain=domain,
        name=domain,
        kind=SourceKind.MEDIA,
        tier=tier,
        org=domain,
        language="en",
        topics=["ai"],
        trust=NewsSourceTrust(authority=0.9),
    )


def _event(primary: str | None, *coverage: str) -> RadarEvent:
    return RadarEvent(
        headline="UK regains pre-release access to frontier models",
        category="Regulation",
        event_date="2026-10-11",
        primary_source=primary,
        coverage=list(coverage),
        verification="primary + independent",
    )


def test_a_subdomain_goes_to_its_own_record_not_the_parent() -> None:
    sources = [_source("google.com"), _source("blog.google.com")]
    found = source_for("blog.google.com", sources)
    assert found is not None
    assert found.domain == "blog.google.com"
    assert source_for("research.google.com", sources) is sources[0]
    assert source_for("notgoogle.com", sources) is None


@pytest.mark.parametrize(
    ("url", "article"),
    [
        ("https://nvidianews.nvidia.com/news", False),
        ("https://www.reuters.com/", False),
        ("https://openai.com/blog", False),
        ("https://arxiv.org/abs/2610.13912", True),
        ("https://www.anthropic.com/news/claude-corps", True),
        ("https://simonwillison.net/2026-10-12", True),
    ],
)
def test_a_homepage_or_section_is_not_an_article(url: str, article: bool) -> None:
    """Живой запрос вернул `nvidianews.nvidia.com/news` вместо статьи."""
    assert looks_like_article(url) is article


def test_urls_are_sorted_by_the_registry_not_by_the_model() -> None:
    """Незнакомый домен идёт в отчёт, а не в конвейер."""
    answer = RadarAnswer(
        events=[
            _event(
                "https://arxiv.org/abs/2610.13912?utm_source=x",
                "https://www.reuters.com/technology/uk-access-2026-10-11/",
                "https://nvidianews.nvidia.com/news",
            ),
            _event("https://arxiv.org/abs/2610.13912", "ftp://example.com/a-b"),
        ],
    )

    ranked = sort_urls(answer, [_source("arxiv.org", tier=2)])

    assert [item.url for _, item in ranked.found] == ["https://arxiv.org/abs/2610.13912"]
    assert ranked.found[0][1].summary is None
    assert dict(ranked.unknown) == {"reuters.com": 1}
    assert ranked.dropped == 2


class _Sonar(httpx.AsyncBaseTransport):
    """Поисковая модель понарошку: один ответ и цена по факту."""

    def __init__(self, answer: dict[str, Any], cost: float = 0.05) -> None:
        self._answer = answer
        self._cost = cost
        self.calls = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        del request
        self.calls += 1
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(self._answer)}}],
                "usage": {"cost": self._cost},
            },
        )


ANSWER = {
    "events": [
        {
            "headline": "RSI-Anything released",
            "category": "AI",
            "event_date": "2026-10-12",
            "primary_source": "https://arxiv.org/abs/2610.13912",
            "coverage": ["https://www.gov.uk/government/news/britain-steps-up"],
            "verification": "primary only",
        },
    ],
}


async def test_found_addresses_enter_the_pipeline_without_text(session: AsyncSession) -> None:
    """Текст и дату даст чтение страницы, а не модель."""
    session.add(_source("arxiv.org", tier=2))
    await session.flush()
    sonar = _Sonar(ANSWER)

    async with httpx.AsyncClient(transport=sonar) as client:
        report = await Radar(session, client).run()

    candidate = await session.scalar(select(NewsCandidate))
    assert candidate is not None
    assert candidate.url == "https://arxiv.org/abs/2610.13912"
    assert candidate.feed_id is None
    assert candidate.summary is None
    assert candidate.state is NewsCandidateState.NEW
    assert report.fresh == 1
    assert report.unknown == {"gov.uk": 1}
    run = await session.scalar(select(NewsRun).where(NewsRun.stage == STAGE))
    assert run is not None
    assert run.stats is not None
    assert run.stats["spent_usd"] == pytest.approx(0.05)


async def test_the_radar_keeps_to_its_daily_dollar(session: AsyncSession) -> None:
    """Прогон не начинается, если с запасом на него предел будет превышен."""
    started = datetime.now(UTC)
    session.add(NewsRun(stage=STAGE, started_at=started, ok=True, stats={"spent_usd": 0.9}))
    await session.flush()
    sonar = _Sonar(ANSWER)

    async with httpx.AsyncClient(transport=sonar) as client:
        report = await Radar(session, client).run()

    assert report.skipped == "daily_limit"
    assert sonar.calls == 0


async def test_yesterdays_radar_spend_does_not_block_today(session: AsyncSession) -> None:
    yesterday = datetime.now(UTC) - timedelta(days=2)
    session.add(
        NewsRun(
            stage=STAGE,
            started_at=yesterday,
            created_at=yesterday,
            ok=True,
            stats={"spent_usd": 0.95},
        ),
    )
    await session.flush()
    sonar = _Sonar(ANSWER)

    async with httpx.AsyncClient(transport=sonar) as client:
        report = await Radar(session, client).run()

    assert report.skipped is None
    assert sonar.calls == 1


async def test_the_machine_budget_sees_triage_vectors_and_radar(session: AsyncSession) -> None:
    """Предохранитель, который видит только письмо, обещает больше, чем держит."""
    started = datetime.now(UTC)
    for stage, cost in (("judge", 0.01), ("cluster", 0.002), (STAGE, 0.05)):
        session.add(NewsRun(stage=stage, started_at=started, ok=True, stats={"spent_usd": cost}))
    session.add(NewsRun(stage="ingest", started_at=started, ok=True, stats={"read": 3}))
    await session.flush()

    spent = await budget(session)

    assert spent.spent_usd == pytest.approx(0.062)


async def test_the_report_names_domains_outside_the_registry(session: AsyncSession) -> None:
    """Кандидат в реестр — решение человека, и отчёт даёт ему материал."""
    started = datetime.now(UTC)
    for hosts in ({"gov.uk": 2, "reuters.com": 1}, {"reuters.com": 2}):
        stats = {"spent_usd": 0.05, "unknown": hosts}
        session.add(NewsRun(stage=STAGE, started_at=started, ok=True, stats=stats))
    await session.flush()

    daily = await collect(session)

    assert daily.radar_usd == pytest.approx(0.10)
    assert daily.radar_unknown == {"reuters.com": 3, "gov.uk": 2}
    assert "reuters.com ×3" in daily.as_text()
