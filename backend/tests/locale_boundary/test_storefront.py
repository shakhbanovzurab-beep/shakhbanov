"""Витрина: ленты, страница статьи, похожие, серия и старые адреса по языкам."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.posts.models import PostSlugHistory
from app.features.posts.repository import PostRepository
from app.shared.enums import Locale
from tests.locale_boundary.conftest import Catalogue

API = "/api/v1/posts"
EN = {"locale": "en"}


async def test_english_feed_holds_only_english_versions(
    client: AsyncClient, catalogue: Catalogue
) -> None:
    """Лента и её счётчик на /en — только материалы с английской версией."""
    body = (await client.get(f"{API}/", params=EN)).json()

    assert [item["title"] for item in body["items"]] == ["In two languages"]
    assert body["total"] == 1
    assert {item["locale"] for item in body["items"]} == {"en"}


async def test_russian_feed_holds_only_russian_versions(
    client: AsyncClient, catalogue: Catalogue
) -> None:
    body = (await client.get(f"{API}/")).json()

    assert {item["title"] for item in body["items"]} == {"Только по-русски", "На двух языках"}
    assert {item["locale"] for item in body["items"]} == {"ru"}


async def test_russian_only_article_is_404_in_english(
    client: AsyncClient, catalogue: Catalogue
) -> None:
    """Ни по русскому адресу, ни по опознавателю английской страницы нет (T-60)."""
    response = await client.get(f"{API}/tolko-po-russki", params=EN)

    assert response.status_code == 404


async def test_english_article_is_served_in_english(
    client: AsyncClient, catalogue: Catalogue
) -> None:
    body = (await client.get(f"{API}/na-dvuh-yazykah-en", params=EN)).json()

    assert body["locale"] == "en"
    assert body["title"] == "In two languages"


async def test_related_and_series_never_cross_the_boundary(
    client: AsyncClient, catalogue: Catalogue
) -> None:
    """Похожие и соседи по серии на /en не предлагают русский материал."""
    related = (await client.get(f"{API}/na-dvuh-yazykah-en/related", params=EN)).json()
    neighbours = (await client.get(f"{API}/na-dvuh-yazykah-en/series", params=EN)).json()
    detail = (await client.get(f"{API}/na-dvuh-yazykah-en", params=EN)).json()

    assert related == []
    assert neighbours == []
    assert detail["series"]["total"] == 1


async def test_popular_and_fresh_are_scoped_to_the_language(
    session: AsyncSession, catalogue: Catalogue
) -> None:
    """Холодный старт рекомендателя не приносит материал другой версии."""
    repo = PostRepository(session)

    popular = await repo.list_popular(10, Locale.EN)
    fresh = await repo.list_fresh(10, Locale.EN)

    assert [post.id for post in popular] == [catalogue.bilingual.id]
    assert [post.id for post in fresh] == [catalogue.bilingual.id]


async def test_old_address_without_english_version_does_not_redirect(
    session: AsyncSession, catalogue: Catalogue
) -> None:
    """Старый слаг русского материала под /en — 404, а не 301 на русский текст."""
    session.add(PostSlugHistory(post_id=catalogue.russian_only.id, slug="staryy-adres"))
    await session.commit()
    repo = PostRepository(session)

    assert await repo.resolve_historical_slug("staryy-adres", Locale.EN) is None
    assert await repo.resolve_historical_slug("staryy-adres", Locale.RU) == "tolko-po-russki"
