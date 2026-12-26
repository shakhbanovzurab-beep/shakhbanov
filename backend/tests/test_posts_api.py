"""Эндпоинты слайса материалов."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category, Series, User, UserSettings
from app.shared.enums import PostStatus
from tests.conftest import make_post

API = "/api/v1/posts"


async def test_list_returns_only_published(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    await make_post(session, author, slug="published", title_ru="Опубликован")
    await make_post(session, author, slug="draft", title_ru="Черновик", status=PostStatus.DRAFT)

    body = (await client.get(f"{API}/")).json()

    assert body["total"] == 1
    assert [item["slug"] for item in body["items"]] == ["published"]


async def test_list_filters_by_author(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Страница автора обязана показывать его материалы, а не всю ленту."""
    guest = User(email="guest@shakhbanov.org", display_name="Гость", slug="guest")
    guest.settings = UserSettings()
    session.add(guest)
    await session.commit()
    await make_post(session, author, slug="mine", title_ru="Моё")
    await make_post(session, guest, slug="theirs", title_ru="Чужое")

    body = (await client.get(f"{API}/", params={"author": "zurab"})).json()

    assert [item["slug"] for item in body["items"]] == ["mine"]
    assert body["total"] == 1


async def test_list_hides_future_publications(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    await make_post(
        session,
        author,
        slug="tomorrow",
        title_ru="Завтра",
        published_at=datetime.now(UTC) + timedelta(days=1),
    )

    assert (await client.get(f"{API}/")).json()["total"] == 0


async def test_list_filters_by_category(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    await make_post(session, author, slug="in-cat", title_ru="В разделе", category=category)
    await make_post(session, author, slug="no-cat", title_ru="Без раздела")

    body = (await client.get(f"{API}/", params={"category": category.slug})).json()

    assert [item["slug"] for item in body["items"]] == ["in-cat"]
    assert body["items"][0]["category"]["name"] == "СТАТИСТИКА"


async def test_list_search_matches_title(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    await make_post(session, author, slug="svd", title_ru="SVD на пальцах")
    await make_post(session, author, slug="p-value", title_ru="p-value не то, что вы думаете")

    body = (await client.get(f"{API}/", params={"q": "пальцах"})).json()

    assert [item["slug"] for item in body["items"]] == ["svd"]


async def test_list_sorts_by_popularity(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Популярное — по просмотрам, а не по дате: читаемая старая статья выше новой."""
    now = datetime.now(UTC)
    await make_post(
        session,
        author,
        slug="loud",
        title_ru="Громкая",
        views=99,
        published_at=now - timedelta(days=9),
    )
    await make_post(session, author, slug="quiet", title_ru="Тихая", views=1, published_at=now)

    popular = (await client.get(f"{API}/", params={"sort": "popular"})).json()
    fresh = (await client.get(f"{API}/")).json()

    assert [item["slug"] for item in popular["items"]] == ["loud", "quiet"]
    assert [item["slug"] for item in fresh["items"]] == ["quiet", "loud"]


async def test_list_paginates(client: AsyncClient, session: AsyncSession, author: User) -> None:
    for i in range(5):
        await make_post(
            session,
            author,
            slug=f"post-{i}",
            title_ru=f"Материал {i}",
            published_at=datetime.now(UTC) - timedelta(days=i),
        )

    page = (await client.get(f"{API}/", params={"limit": 2, "offset": 2})).json()

    assert page["total"] == 5
    assert len(page["items"]) == 2
    assert page["items"][0]["slug"] == "post-2"


async def test_detail_returns_body_and_toc(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    await make_post(session, author, slug="brain", title_ru="Мозг — не PostgreSQL")

    body = (await client.get(f"{API}/brain")).json()

    assert body["title"] == "Мозг — не PostgreSQL"
    assert "<h1>" in body["body_html"]
    assert [item["title"] for item in body["toc"]] == ["Раздел"]
    assert body["author"]["display_name"] == "Зураб Шахбанов"
    assert body["seo_title"] == "Мозг — не PostgreSQL"


async def test_detail_respects_locale_header(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    await make_post(
        session,
        author,
        slug="bilingual",
        title_ru="Двуязычный",
        title_en="Bilingual",
    )

    ru = (await client.get(f"{API}/bilingual")).json()
    en = (await client.get(f"{API}/bilingual", headers={"X-Locale": "en"})).json()

    assert ru["title"] == "Двуязычный"
    assert en["title"] == "Bilingual"
    assert sorted(en["available_locales"]) == ["en", "ru"]


async def test_detail_404_when_locale_missing(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Нет версии на языке — нет страницы: русский текст под /en запрещён (T-60)."""
    await make_post(session, author, slug="ru-only", title_ru="Только по-русски")

    response = await client.get(f"{API}/ru-only", headers={"X-Locale": "en"})

    assert response.status_code == 404


async def test_detail_404_for_unknown_slug(client: AsyncClient) -> None:
    response = await client.get(f"{API}/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_detail_404_for_draft(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    await make_post(session, author, slug="secret", title_ru="Секрет", status=PostStatus.DRAFT)

    assert (await client.get(f"{API}/secret")).status_code == 404


async def test_series_neighbours_are_ordered(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
    series: Series,
) -> None:
    for position in (3, 1, 2):
        await make_post(
            session,
            author,
            slug=f"part-{position}",
            title_ru=f"Часть {position}",
            series=series,
            series_position=position,
        )

    body = (await client.get(f"{API}/part-1/series")).json()

    assert [item["slug"] for item in body] == ["part-2", "part-3"]


async def test_detail_reports_series_total(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
    series: Series,
) -> None:
    for position in (1, 2):
        await make_post(
            session,
            author,
            slug=f"chapter-{position}",
            title_ru=f"Глава {position}",
            series=series,
            series_position=position,
        )

    body = (await client.get(f"{API}/chapter-1")).json()

    assert body["series"]["total"] == 2
    assert body["series"]["title"] == "Временные ряды с нуля"


async def test_progress_requires_authentication(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    post = await make_post(session, author, slug="guarded", title_ru="Под защитой")

    response = await client.post(
        f"{API}/{post.id}/progress",
        json={"percent": 0.5, "scroll_depth": 0.5, "seconds_spent": 30},
    )

    assert response.status_code == 401


async def test_continue_reading_requires_authentication(client: AsyncClient) -> None:
    assert (await client.get(f"{API}/continue")).status_code == 401


async def test_stats_endpoint_returns_live_counters(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Счётчики доступны отдельно от статьи: страница кэшируется, они — нет."""
    await make_post(session, author, slug="counted", title_ru="Со счётчиками", views=42)

    response = await client.get(f"{API}/counted/stats")

    assert response.status_code == 200
    assert response.json()["views"] == 42


async def test_stats_endpoint_hides_unpublished(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Черновик не отдаёт счётчики так же, как не отдаёт себя целиком."""
    await make_post(
        session, author, slug="draft-stats", title_ru="Черновик", status=PostStatus.DRAFT
    )

    assert (await client.get(f"{API}/draft-stats/stats")).status_code == 404
