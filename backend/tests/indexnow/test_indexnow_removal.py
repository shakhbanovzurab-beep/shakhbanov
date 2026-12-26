"""Сверка на настоящей базе: удаление, переезд и застрявшие адреса.

Выход из карты сайта — повод проверить, а не доказательство удаления. Здесь
проверяется, что удаление уходит только тогда, когда база объясняет уход и
ответ сайта его подтверждает, и что застрявший адрес не исчезает из очереди сам.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.seo.indexnow.models import IndexNowBatch, UrlKind
from app.features.seo.models import Redirect
from app.models import PostSlugHistory, User
from app.shared.enums import Locale, PostStatus
from tests.conftest import make_post
from tests.indexnow.conftest import SITE, FakeApi, FakeSite, Gonets, journal_row, page, seeded

pytestmark = pytest.mark.usefixtures("production")


async def test_unpublished_post_is_reported_after_the_site_says_404(
    gonets: Gonets,
    api: FakeApi,
    site: FakeSite,
    session: AsyncSession,
    author: User,
) -> None:
    post = await seeded(gonets, session, author)
    url = f"{SITE}/blog/vector"
    post.status = PostStatus.ARCHIVED
    await session.commit()
    site.answer(url, 410)

    await gonets.run()

    assert url in api.sent
    row = await journal_row(session, url)
    assert row is not None
    assert row.notified_kind == UrlKind.GONE
    assert row.problem is None

async def test_removal_that_the_site_denies_is_held_not_dropped(
    gonets: Gonets,
    api: FakeApi,
    site: FakeSite,
    session: AsyncSession,
    author: User,
    telegram: list[str],
) -> None:
    """Сайт ещё отдаёт 200: удаление не отправляется, адрес висит и поднимает тревогу."""
    post = await seeded(gonets, session, author)
    url = f"{SITE}/blog/vector"
    post.status = PostStatus.DRAFT
    await session.commit()

    await gonets.run()
    await gonets.run()

    assert url not in api.sent
    row = await journal_row(session, url)
    assert row is not None
    assert row.pending_kind == UrlKind.GONE
    assert row.attempts == 2
    assert row.problem is not None
    assert "ожидался 404, 410" in row.problem

    row.problem_since = datetime.now(UTC) - timedelta(hours=30)
    await session.commit()
    await gonets.run()
    assert any(url in text for text in telegram)
    assert (await journal_row(session, url)) is not None

    site.answer(url, 404)
    await gonets.run()
    fixed = await journal_row(session, url)
    assert fixed is not None
    assert fixed.notified_kind == UrlKind.GONE
    assert fixed.problem is None
    assert url in api.sent

async def test_published_page_missing_from_the_map_is_a_contradiction(
    gonets: Gonets,
    api: FakeApi,
    site: FakeSite,
    session: AsyncSession,
    author: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Выход из карты — не доказательство: база говорит «опубликован», значит не шлём."""
    monkeypatch.setattr(settings, "enabled_locales", (Locale.RU, Locale.EN))
    await make_post(session, author, slug="both", title_ru="Оба", title_en="Both")
    await gonets.sync().seed()
    url = f"{SITE}/en/blog/both-en"
    monkeypatch.setattr(settings, "enabled_locales", (Locale.RU,))
    site.answer(url, 404)

    await gonets.run()

    assert url not in api.sent
    row = await journal_row(session, url)
    assert row is not None
    assert row.problem is not None
    assert "опубликован" in row.problem

async def test_slug_change_reports_both_addresses(
    gonets: Gonets,
    api: FakeApi,
    site: FakeSite,
    session: AsyncSession,
    author: User,
) -> None:
    post = await seeded(gonets, session, author)
    old, new = f"{SITE}/blog/vector", f"{SITE}/blog/vektor"
    post.slug = "vektor"
    post.translations[0].slug = "vektor"
    session.add(PostSlugHistory(post_id=post.id, slug="vector"))
    await session.commit()
    site.answer(old, 308, location=new)

    await gonets.run()

    assert {old, new} <= api.sent

async def test_closed_from_index_needs_noindex_on_the_page(
    gonets: Gonets,
    api: FakeApi,
    site: FakeSite,
    session: AsyncSession,
    author: User,
) -> None:
    post = await seeded(gonets, session, author)
    url = f"{SITE}/blog/vector"
    post.is_indexable = False
    await session.commit()
    site.html(url, page(url, robots="noindex, follow"))

    await gonets.run()

    assert url in api.sent

async def test_live_page_with_foreign_canonical_is_held(
    gonets: Gonets,
    api: FakeApi,
    site: FakeSite,
    session: AsyncSession,
    author: User,
) -> None:
    await seeded(gonets, session, author)
    await make_post(session, author, slug="new", title_ru="Новый")
    url = f"{SITE}/blog/new"
    site.html(url, page(url, canonical=f"{SITE}/blog/vector"))

    await gonets.run()

    assert url not in api.sent
    row = await journal_row(session, url)
    assert row is not None
    assert row.problem is not None
    assert "canonical" in row.problem

async def test_legacy_addresses_only_with_bulk(
    gonets: Gonets,
    api: FakeApi,
    site: FakeSite,
    session: AsyncSession,
    author: User,
) -> None:
    """T-52: старые адреса из карты переезда — только в ручной пакетной отправке."""
    await seeded(gonets, session, author)
    session.add(Redirect(old_path="/2fa", new_path=None, status=410))
    session.add(Redirect(old_path="/gradientnyy-spusk", new_path="/blog/vector", status=301))
    await session.commit()
    site.answer(f"{SITE}/2fa", 410)
    site.answer(f"{SITE}/gradientnyy-spusk", 301, location=f"{SITE}/blog/vector")

    assert (await gonets.run(legacy=True)).refused is not None
    assert (await gonets.run()).planned == 0

    report = await gonets.run(bulk=True, legacy=True)

    assert {f"{SITE}/2fa", f"{SITE}/gradientnyy-spusk"} <= api.sent
    assert report.held == 0

async def test_forget_takes_a_stuck_address_off_the_queue_with_a_reason(
    gonets: Gonets,
    api: FakeApi,
    site: FakeSite,
    session: AsyncSession,
    author: User,
) -> None:
    post = await seeded(gonets, session, author)
    url = f"{SITE}/blog/vector"
    post.status = PostStatus.DRAFT
    await session.commit()
    # Единственная статья снята — архив автора пуст и честно отвечает 404.
    site.answer(f"{SITE}/author/zurab", 404)
    await gonets.run()

    assert await gonets.sync().forget(url, "снята навсегда, ответ сайта чиним отдельно")

    assert (await gonets.run()).planned == 0
    assert url not in api.sent
    batch = await session.scalar(select(IndexNowBatch).where(IndexNowBatch.reason == "forget"))
    assert batch is not None
    assert batch.error is not None
    assert "снята навсегда" in batch.error
    assert not await gonets.sync().forget(f"{SITE}/blog/nothing", "нечего снимать")
