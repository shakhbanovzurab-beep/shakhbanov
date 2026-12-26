"""Сверка на настоящей базе: что уходит поисковикам о новых и правленых адресах."""

from datetime import UTC, datetime, timedelta

import pytest
from defusedxml.ElementTree import fromstring
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.seo.indexnow.models import IndexNowBatch, IndexNowUrl, UrlKind
from app.features.seo.service import SeoService
from app.features.seo.sitemap_entries import SITEMAP_NS, SITEMAP_SECTIONS
from app.models import Category, Tag, User
from app.shared.enums import Locale
from tests.conftest import make_post
from tests.indexnow.conftest import KEY, SITE, FakeApi, Gonets, journal_row, seeded

pytestmark = pytest.mark.usefixtures("production")


async def _sitemap_urls(session: AsyncSession) -> set[str]:
    service = SeoService(session)
    found: set[str] = set()
    for section in SITEMAP_SECTIONS:
        body = await service.sitemap(section)
        assert body is not None
        found.update(el.text or "" for el in fromstring(body).iter(f"{{{SITEMAP_NS}}}loc"))
    return found


async def test_indexable_urls_are_exactly_the_sitemap(
    session: AsyncSession,
    author: User,
    category: Category,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Список для IndexNow и XML карты — один и тот же набор адресов."""
    monkeypatch.setattr(settings, "enabled_locales", (Locale.RU, Locale.EN))
    await make_post(session, author, slug="a", title_ru="А", title_en="A", category=category)
    await make_post(session, author, slug="b", title_ru="Б")

    urls = await SeoService(session).indexable_urls()

    assert set(urls) == await _sitemap_urls(session)
    assert f"{SITE}/en/blog/a-en" in urls

async def test_nothing_happens_on_the_test_host(
    gonets: Gonets,
    api: FakeApi,
    session: AsyncSession,
    author: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T-50: чужой хост — ни запроса, ни строки журнала."""
    monkeypatch.setattr(settings, "site_url", "https://test.shakhbanov.org")
    await make_post(session, author, slug="x", title_ru="Икс")

    report = await gonets.run(bulk=True)

    assert report.refused is not None
    assert api.payloads == []
    assert await session.scalar(select(IndexNowUrl)) is None

async def test_empty_journal_never_sends_automatically(
    gonets: Gonets,
    api: FakeApi,
    session: AsyncSession,
    author: User,
    telegram: list[str],
) -> None:
    """Первый прогон на боевом хосте — только руками: иначе он отправил бы всю карту."""
    await make_post(session, author, slug="x", title_ru="Икс")

    report = await gonets.run()

    assert report.refused is not None
    assert "журнал не заведён" in report.refused
    assert api.payloads == []
    assert any("IndexNow" in text for text in telegram)

async def test_seed_records_without_sending_and_then_nothing_is_due(
    gonets: Gonets,
    api: FakeApi,
    session: AsyncSession,
    author: User,
) -> None:
    await seeded(gonets, session, author)

    report = await gonets.run()

    assert api.payloads == []
    assert report.planned == 0
    second = await gonets.sync().seed()
    assert second.refused is not None

async def test_new_post_sends_only_indexable_addresses(
    gonets: Gonets,
    api: FakeApi,
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    """Новая статья, её рубрика и указатели — да; тег ниже порога и служебное — нет."""
    await seeded(gonets, session, author)
    thin = Tag(slug="thin", name_ru="Тонкий", name_en="Thin")
    session.add(thin)
    await make_post(session, author, slug="rfm", title_ru="RFM", category=category, tags=[thin])

    report = await gonets.run()

    sent = api.sent
    assert f"{SITE}/blog/rfm" in sent
    assert f"{SITE}/category/statistics" in sent
    assert f"{SITE}/tag/thin" not in sent
    assert sent <= set(await SeoService(session).indexable_urls())
    assert not any(part in url for url in sent for part in ("/api/", "/admin", "/account"))
    assert report.sent == len(sent)
    assert api.payloads[0]["key"] == KEY

    again = await gonets.run()
    assert again.planned == 0
    assert len(api.payloads) == 1

async def test_republishing_without_edits_sends_nothing_but_an_edit_does(
    gonets: Gonets,
    api: FakeApi,
    session: AsyncSession,
    author: User,
) -> None:
    post = await seeded(gonets, session, author)
    assert (await gonets.run()).planned == 0

    post.content_updated_at = datetime.now(UTC) + timedelta(minutes=5)
    await session.commit()
    await gonets.run()

    assert f"{SITE}/blog/vector" in api.sent
    assert f"{SITE}/about-me" not in api.sent

async def test_both_language_versions_go_under_their_own_addresses(
    gonets: Gonets,
    api: FakeApi,
    session: AsyncSession,
    author: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "enabled_locales", (Locale.RU, Locale.EN))
    await seeded(gonets, session, author)
    await make_post(session, author, slug="gradient", title_ru="Градиент", title_en="Gradient")

    await gonets.run()

    assert {f"{SITE}/blog/gradient", f"{SITE}/en/blog/gradient-en"} <= api.sent
    assert f"{SITE}/en/blog/gradient" not in api.sent

async def test_bulk_threshold_holds_automatic_runs(
    gonets: Gonets,
    api: FakeApi,
    session: AsyncSession,
    author: User,
    monkeypatch: pytest.MonkeyPatch,
    telegram: list[str],
) -> None:
    await seeded(gonets, session, author)
    monkeypatch.setattr(settings, "indexnow_max_batch", 1)
    await make_post(session, author, slug="many", title_ru="Много")

    refused = await gonets.run()

    assert refused.refused is not None
    assert "порога" in refused.refused
    assert api.payloads == []
    assert telegram

    manual = await gonets.run(bulk=True)
    assert manual.sent > 1
    assert f"{SITE}/blog/many" in api.sent

async def test_temporary_failure_is_retried_and_journaled(
    gonets: Gonets,
    api: FakeApi,
    session: AsyncSession,
    author: User,
) -> None:
    await seeded(gonets, session, author)
    await make_post(session, author, slug="retry", title_ru="Повтор")
    api.statuses = [503, 200]

    report = await gonets.run()

    assert report.sent > 0
    assert report.status == 200
    assert len(gonets.pauses) == 1
    batch = await session.scalar(select(IndexNowBatch).where(IndexNowBatch.reason == "sync"))
    assert batch is not None
    assert batch.outcome == "accepted"
    assert batch.attempts == 2
    assert f"{SITE}/blog/retry" in batch.urls

async def test_rejected_key_keeps_the_queue_and_alerts(
    gonets: Gonets,
    api: FakeApi,
    session: AsyncSession,
    author: User,
    telegram: list[str],
) -> None:
    await seeded(gonets, session, author)
    await make_post(session, author, slug="key", title_ru="Ключ")
    api.statuses = [403]

    report = await gonets.run()

    url = f"{SITE}/blog/key"
    assert report.sent == 0
    row = await journal_row(session, url)
    assert row is not None
    assert row.pending_kind == UrlKind.LIVE
    assert any("отверг" in text for text in telegram)

    again = await gonets.run()
    assert again.sent > 0
    fixed = await journal_row(session, url)
    assert fixed is not None
    assert fixed.notified_kind == UrlKind.LIVE
