"""Раздел новостей `/news` (D-09, N-01): адрес, карта сайта, фид и лента статей."""

from defusedxml.ElementTree import fromstring
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.posts.md_files import public_path
from app.features.seo.service import SeoService
from app.features.seo.sitemap_entries import SITEMAP_NS
from app.models import Category, User
from app.shared.enums import Locale
from app.shared.paths import article_path, post_section
from tests.conftest import make_post

SM = f"{{{SITEMAP_NS}}}"


async def _news_category(session: AsyncSession) -> Category:
    category = Category(slug="news", name_ru="Новости", name_en="News")
    session.add(category)
    await session.flush()
    return category


def test_news_lives_in_its_own_section() -> None:
    """Раздел адреса выводится из рубрики; всё, что не новость, — статья."""
    assert post_section("news") == "news"
    assert post_section("deploy") == "blog"
    assert post_section(None) == "blog"
    assert article_path(Locale.RU, "python-3-15", "news") == "/news/python-3-15"
    assert article_path(Locale.EN, "python-3-15-is-out", "news") == "/en/news/python-3-15-is-out"
    assert public_path(Locale.RU, "deploy-airflow") == "/blog/deploy-airflow"


async def test_sitemap_puts_news_under_news(session: AsyncSession, author: User) -> None:
    """Новость — в `/news/…`, архив `/news` — в постоянных страницах, `/category/news` — нигде."""
    news = await _news_category(session)
    await make_post(session, author, slug="python-3-15", title_ru="Вышел Python 3.15", category=news)
    await make_post(session, author, slug="deploy-airflow", title_ru="Airflow")
    service = SeoService(session)

    posts = {el.text or "" for el in fromstring(await service.sitemap("posts")).iter(f"{SM}loc")}
    pages = {el.text or "" for el in fromstring(await service.sitemap("pages")).iter(f"{SM}loc")}
    taxonomy = {el.text or "" for el in fromstring(await service.sitemap("taxonomy")).iter(f"{SM}loc")}

    assert any(url.endswith("/news/python-3-15") for url in posts)
    assert not any(url.endswith("/blog/python-3-15") for url in posts)
    assert any(url.endswith("/blog/deploy-airflow") for url in posts)
    assert any(url.endswith("/news") for url in pages)
    assert not any(url.endswith("/category/news") for url in taxonomy)


async def test_sitemap_has_no_empty_news_archive(session: AsyncSession, author: User) -> None:
    """Без единой новости архив отвечает 404 — и в карте его нет."""
    await make_post(session, author, slug="deploy-airflow", title_ru="Airflow")

    pages = fromstring(await SeoService(session).sitemap("pages"))

    assert not any((el.text or "").endswith("/news") for el in pages.iter(f"{SM}loc"))


async def test_blog_feed_leaves_news_to_its_own_feed(session: AsyncSession, author: User) -> None:
    """Фид блога без новостей; у новостей свой фид, и ссылки в нём — на `/news`."""
    news = await _news_category(session)
    await make_post(session, author, slug="python-3-15", title_ru="Вышел Python 3.15", category=news)
    await make_post(session, author, slug="deploy-airflow", title_ru="Airflow")
    service = SeoService(session)

    blog = (await service.rss(Locale.RU)).decode()
    news_feed = (await service.rss(Locale.RU, category="news")).decode()

    assert "deploy-airflow" in blog
    assert "python-3-15" not in blog
    assert "/news/python-3-15" in news_feed


async def test_post_list_can_exclude_news(
    client: AsyncClient, session: AsyncSession, author: User
) -> None:
    """Лента статей на главной и в `/blog` просит список без новостей."""
    news = await _news_category(session)
    await make_post(session, author, slug="python-3-15", title_ru="Вышел Python 3.15", category=news)
    await make_post(session, author, slug="deploy-airflow", title_ru="Airflow")
    await session.commit()

    articles = await client.get("/api/v1/posts/", params={"exclude_category": "news"})
    only_news = await client.get("/api/v1/posts/", params={"category": "news"})

    assert articles.status_code == 200
    assert [item["slug"] for item in articles.json()["items"]] == ["deploy-airflow"]
    assert [item["slug"] for item in only_news.json()["items"]] == ["python-3-15"]
