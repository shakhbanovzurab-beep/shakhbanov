"""Машинные форматы для поисковых и AI-краулеров."""

import pytest
from defusedxml.ElementTree import fromstring
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.seo.service import SeoService
from app.features.seo.sitemap_entries import SITEMAP_NS, SITEMAP_SECTIONS, XHTML_NS
from app.models import Category, Tag, User
from app.shared.enums import Locale, PostStatus
from tests.conftest import make_post

SM = f"{{{SITEMAP_NS}}}"


async def test_sitemap_lists_published_posts(session: AsyncSession, author: User) -> None:
    await make_post(session, author, slug="live", title_ru="Живой")
    await make_post(session, author, slug="draft", title_ru="Черновик", status=PostStatus.DRAFT)

    root = fromstring(await SeoService(session).sitemap("posts"))

    locations = [el.text for el in root.iter(f"{SM}loc")]
    assert any(url.endswith("/blog/live") for url in locations if url)
    assert not any("draft" in (url or "") for url in locations)


async def test_sitemap_excludes_noindex_posts(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="hidden", title_ru="Скрытый")
    post.is_indexable = False
    await session.commit()

    root = fromstring(await SeoService(session).sitemap("posts"))

    assert not any("hidden" in (el.text or "") for el in root.iter(f"{SM}loc"))


async def test_sitemap_has_hreflang_alternates(
    session: AsyncSession,
    author: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """При двух включённых языках у материала с переводом есть альтернативы."""
    monkeypatch.setattr(settings, "enabled_locales", (Locale.RU, Locale.EN))
    await make_post(session, author, slug="both", title_ru="Оба", title_en="Both")

    root = fromstring(await SeoService(session).sitemap("posts"))

    links = list(root.iter(f"{{{XHTML_NS}}}link"))
    hreflangs = {link.get("hreflang") for link in links}
    assert {"ru", "en", "x-default"} <= hreflangs


async def test_sitemap_prints_the_address_of_each_language_version(
    session: AsyncSession,
    author: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Слаг принадлежит языковой версии, и карта печатает адрес каждой.

    Раньше строка материала знала один путь и подставляла его обоим языкам:
    английская версия объявлялась живущей по транслитерации русского
    заголовка — по адресу, которого у неё нет.
    """
    monkeypatch.setattr(settings, "enabled_locales", (Locale.RU, Locale.EN))
    await make_post(session, author, slug="psihologiya-mass", title_ru="Оба", title_en="Both")

    root = fromstring(await SeoService(session).sitemap("posts"))

    locations = {el.text for el in root.iter(f"{SM}loc")}
    assert any(url.endswith("/blog/psihologiya-mass") for url in locations if url)
    assert any(url.endswith("/en/blog/psihologiya-mass-en") for url in locations if url)

    # Альтернативы ведут на разные адреса, а не на один под двумя префиксами.
    alternates = {
        (link.get("hreflang"), link.get("href"))
        for link in root.iter(f"{{{XHTML_NS}}}link")
    }
    english = {href for lang, href in alternates if lang == "en"}
    russian = {href for lang, href in alternates if lang == "ru"}
    assert english == {url for url in locations if (url or "").endswith("/en/blog/psihologiya-mass-en")}
    assert russian == {url for url in locations if (url or "").endswith("/blog/psihologiya-mass")}


async def test_rss_links_to_the_address_of_its_language(
    session: AsyncSession,
    author: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "enabled_locales", (Locale.RU, Locale.EN))
    await make_post(session, author, slug="psihologiya-mass", title_ru="Оба", title_en="Both")

    feed = (await SeoService(session).rss(Locale.EN)).decode()

    assert "/en/blog/psihologiya-mass-en" in feed


async def test_sitemap_omits_hreflang_for_single_locale(
    session: AsyncSession,
    author: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Один включённый язык — никаких альтернатив и никаких /en-адресов.

    Английский префикс существовал в маршрутах раньше английского контента:
    карта сайта звала краулера на русские страницы, объявляя их английской
    версией. Пока перевода нет, языковой версии нет тоже.
    """
    monkeypatch.setattr(settings, "enabled_locales", (Locale.RU,))
    await make_post(session, author, slug="both", title_ru="Оба", title_en="Both")

    root = fromstring(await SeoService(session).sitemap("posts"))

    assert list(root.iter(f"{{{XHTML_NS}}}link")) == []
    locations = [el.text or "" for el in root.iter(f"{SM}loc")]
    assert locations
    assert not any("/en/" in url for url in locations)


async def test_sitemap_root_url_has_no_trailing_slash(session: AsyncSession) -> None:
    """Главная в карте совпадает с тем, что страница объявляет каноническим.

    Адрес со слэшем отвечал редиректом, и проверка «URL из карты == canonical»
    расходилась на ровном месте.
    """
    root = fromstring(await SeoService(session).sitemap("pages"))
    locations = [el.text or "" for el in root.iter(f"{SM}loc")]
    assert settings.site_url in locations
    assert f"{settings.site_url}/" not in locations


async def test_sitemap_entries_carry_priority_and_changefreq(
    session: AsyncSession,
    author: User,
) -> None:
    await make_post(session, author, slug="p", title_ru="Материал")

    root = fromstring(await SeoService(session).sitemap("posts"))

    first = next(iter(root.iter(f"{SM}url")))
    assert first.findtext(f"{SM}priority")
    assert first.findtext(f"{SM}changefreq")
    assert first.findtext(f"{SM}lastmod")


async def test_sitemap_includes_categories(
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    await make_post(session, author, slug="c", title_ru="С разделом", category=category)

    root = fromstring(await SeoService(session).sitemap("taxonomy"))

    assert any("/category/statistics" in (el.text or "") for el in root.iter(f"{SM}loc"))


async def test_sitemap_index_lists_every_section(session: AsyncSession, author: User) -> None:
    await make_post(session, author, slug="indexed", title_ru="В карте")

    root = fromstring(await SeoService(session).sitemap_index())

    locations = [el.text or "" for el in root.iter(f"{SM}loc")]
    assert len(locations) == len(SITEMAP_SECTIONS)
    for section in SITEMAP_SECTIONS:
        assert any(url.endswith(f"/sitemap-{section}.xml") for url in locations)


async def test_sitemap_covers_tags_and_authors(session: AsyncSession, author: User) -> None:
    """Теги и авторы — такие же узлы карты, как разделы.

    Материалов у тега здесь столько, чтобы он прошёл порог индексации: тег с
    одним материалом в карту больше не попадает намеренно, и проверять на нём
    «теги вообще есть в карте» значило бы проверять два правила разом.
    """
    tag = Tag(slug="stl", name_ru="STL", name_en="STL")
    session.add(tag)
    await session.commit()
    for number in range(settings.tag_index_threshold):
        await make_post(session, author, slug=f"tagged-{number}", title_ru="С тегом", tags=[tag])

    root = fromstring(await SeoService(session).sitemap("taxonomy"))

    locations = [el.text or "" for el in root.iter(f"{SM}loc")]
    assert any(url.endswith("/tag/stl") for url in locations)
    assert any(url.endswith("/author/zurab") for url in locations)


async def test_sitemap_skips_empty_taxonomy(
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    """Раздел без единого материала — тонкая страница, звать на неё нечем."""
    empty = Category(slug="empty", name_ru="ПУСТО", name_en="EMPTY")
    session.add(empty)
    await session.commit()
    await make_post(session, author, slug="filled", title_ru="Есть", category=category)

    root = fromstring(await SeoService(session).sitemap("taxonomy"))

    locations = [el.text or "" for el in root.iter(f"{SM}loc")]
    assert any(url.endswith("/category/statistics") for url in locations)
    assert not any(url.endswith("/category/empty") for url in locations)


async def test_rss_contains_recent_posts(session: AsyncSession, author: User) -> None:
    await make_post(session, author, slug="fresh", title_ru="Свежий материал")

    root = fromstring(await SeoService(session).rss())

    titles = [el.text for el in root.iter("title")]
    assert "Свежий материал" in titles
    assert root.find("channel/language") is not None


async def test_rss_respects_locale(session: AsyncSession, author: User) -> None:
    await make_post(session, author, slug="bi", title_ru="Русский", title_en="English")

    root = fromstring(await SeoService(session).rss(Locale.EN))

    assert "English" in [el.text for el in root.iter("title")]


async def test_rss_can_be_narrowed_to_a_section(
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    await make_post(session, author, slug="in", title_ru="В разделе", category=category)
    await make_post(session, author, slug="out", title_ru="Вне раздела")

    root = fromstring(await SeoService(session).rss(Locale.RU, category="statistics"))

    titles = [el.text for el in root.iter("title")]
    assert "В разделе" in titles
    assert "Вне раздела" not in titles


async def test_rss_declares_its_own_address(session: AsyncSession) -> None:
    """Без self-ссылки агрегатор не умеет обновить подписку при переезде."""
    root = fromstring(await SeoService(session).rss())

    self_link = root.find("channel/{http://www.w3.org/2005/Atom}link")
    assert self_link is not None
    assert self_link.get("rel") == "self"
    assert (self_link.get("href") or "").endswith("/rss.xml")


async def test_robots_blocks_crawling_by_default(session: AsyncSession) -> None:
    """Умолчание запрещающее: забытая настройка оставляет хост вне индекса."""
    assert "Disallow: /" in SeoService(session).robots()


async def test_robots_blocks_production_environment_without_permission(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Продовый режим приложения сам по себе не открывает индексацию.

    Тестовый стенд поднят с ENVIRONMENT=production ради продовых режимов
    ошибок и логов. Если бы robots.txt читал `is_production`, стенд ушёл бы в
    индекс дублем основного сайта.
    """
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "allow_indexing", False)

    assert "Disallow: /" in SeoService(session).robots()


async def test_robots_when_indexing_allowed_admits_ai_crawlers(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "allow_indexing", True)

    robots = SeoService(session).robots()

    assert "User-agent: GPTBot" in robots
    assert "User-agent: PerplexityBot" in robots
    assert "User-agent: ClaudeBot" in robots
    assert "Disallow: /admin" in robots
    assert f"Sitemap: {settings.site_url}/sitemap.xml" in robots
    assert "\nDisallow: /\n" not in robots


async def test_seo_endpoints_are_served_from_root(client: AsyncClient) -> None:
    """Машинные форматы лежат в корне домена.

    JSON-LD здесь нет намеренно: разметку строит фронтенд, который её и
    отдаёт. Второй реализации на бэкенде больше не существует — она была
    недостижима через прокси, но покрыта тестами, и те создавали уверенность
    в коде, который не видел ни один читатель.
    """
    sitemap = await client.get("/sitemap.xml")
    rss = await client.get("/rss.xml")
    robots = await client.get("/robots.txt")

    for section in SITEMAP_SECTIONS:
        assert (await client.get(f"/sitemap-{section}.xml")).status_code == 200
    assert sitemap.status_code == 200
    assert sitemap.headers["content-type"].startswith("application/xml")
    assert rss.headers["content-type"].startswith("application/rss+xml")
    assert robots.status_code == 200


async def test_sitemap_is_cacheable(client: AsyncClient) -> None:
    response = await client.get("/sitemap.xml")

    assert "max-age" in response.headers["cache-control"]


async def test_machine_formats_answer_head(client: AsyncClient) -> None:
    """Машинные форматы отвечают и на HEAD.

    Краулеры и мониторинги спрашивают HEAD, чтобы не качать тело. FastAPI по
    умолчанию регистрирует только GET и отвечает на HEAD 405 — для robots.txt
    это ещё и регресс: пока файл отдавал прокси, HEAD работал.
    """
    for path in ("/robots.txt", "/sitemap.xml", "/rss.xml"):
        assert (await client.head(path)).status_code == 200


# --- Порог индексации тега ---


async def test_thin_tag_stays_out_of_sitemap(session: AsyncSession, author: User) -> None:
    """Тег ниже порога в карту не попадает.

    Страница такого тега отвечает `noindex`, и адрес, зовущий краулера на
    неиндексируемую страницу, — прямое противоречие внутри самой карты.
    """
    thin = Tag(slug="thin", name_ru="Тонкий", name_en="Thin")
    fat = Tag(slug="fat", name_ru="Полный", name_en="Fat")
    session.add_all([thin, fat])
    await session.flush()

    await make_post(session, author, slug="a", title_ru="А", tags=[thin, fat])
    for number in range(2, 5):
        await make_post(session, author, slug=f"p{number}", title_ru=f"П{number}", tags=[fat])

    root = fromstring(await SeoService(session).sitemap("taxonomy"))
    locations = [node.text or "" for node in root.iter(f"{SM}loc")]

    assert any(url.endswith("/tag/fat") for url in locations), "тег с 4 материалами обязан быть"
    assert not any(url.endswith("/tag/thin") for url in locations), "тег с 1 материалом — тонкий"


async def test_threshold_is_a_setting(
    session: AsyncSession,
    author: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Порог — редакционное решение, а не константа протокола."""
    tag = Tag(slug="one", name_ru="Один", name_en="One")
    session.add(tag)
    await session.flush()
    await make_post(session, author, slug="single", title_ru="Один", tags=[tag])

    monkeypatch.setattr(settings, "tag_index_threshold", 1)
    root = fromstring(await SeoService(session).sitemap("taxonomy"))
    assert any((node.text or "").endswith("/tag/one") for node in root.iter(f"{SM}loc"))
