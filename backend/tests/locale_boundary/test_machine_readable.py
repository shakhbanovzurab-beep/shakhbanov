"""Счётчики таксономии, RSS и карта сайта по языкам."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.seo.feeds import Feeds
from app.features.seo.sitemap import SitemapBuilder
from app.shared.enums import Locale
from tests.locale_boundary.conftest import Catalogue

TAXONOMY = "/api/v1/taxonomy"


async def test_taxonomy_counts_only_versions_of_the_language(
    client: AsyncClient, catalogue: Catalogue
) -> None:
    """Серия и раздел на /en считают только английские версии."""
    series = (await client.get(f"{TAXONOMY}/series", params={"locale": "en"})).json()
    categories = (await client.get(f"{TAXONOMY}/categories", params={"locale": "en"})).json()

    assert [item["post_count"] for item in series] == [1]
    assert [item["post_count"] for item in categories] == [1]


async def test_english_feed_has_no_russian_items(
    session: AsyncSession, catalogue: Catalogue
) -> None:
    feed = (await Feeds(session).rss(Locale.EN)).decode()

    assert "In two languages" in feed
    assert "Только по-русски" not in feed
    assert "tolko-po-russki" not in feed


async def test_sitemap_lists_english_addresses_only_for_english_versions(
    session: AsyncSession,
    catalogue: Catalogue,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Английский адрес в карте — только у версии, которая есть на английском."""
    monkeypatch.setattr(settings, "enabled_locales", (Locale.RU, Locale.EN))
    builder = SitemapBuilder(session)

    posts = (await builder.sitemap("posts")) or b""
    taxonomy = (await builder.sitemap("taxonomy")) or b""

    assert b"/en/blog/tolko-po-russki" not in posts
    assert b"/en/blog/na-dvuh-yazykah-en" in posts
    assert b"/en/series/time-series-from-scratch" in taxonomy
