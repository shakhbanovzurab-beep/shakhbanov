"""Шардинг карты сайта под нагрузкой, которой у блога ещё нет.

Масштабируемость нельзя вывести из двадцати одной статьи: и срез списка, и
подсчёт лимита по строкам выборки вместо выведенных адресов проходят на такой
выборке одинаково успешно. Здесь синтетика — единственная форма доказательства.

Материалы создаются пакетной вставкой по столбцам, а не фабрикой `make_post`:
пятьдесят тысяч коммитов ORM шли бы минутами и проверяли бы скорость фабрики,
а не поведение карты.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from defusedxml.ElementTree import fromstring
from sqlalchemy import insert, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.seo.service import SeoService
from app.features.seo.sitemap_entries import (
    MAX_URLS_PER_SITEMAP,
    SITEMAP_NS,
    entries_per_shard,
    parse_shard,
    shard_path,
)
from app.models import Post, PostTranslation, User
from app.shared.enums import Locale, PostStatus

SM = f"{{{SITEMAP_NS}}}"
BATCH = 5_000


async def seed(
    session: AsyncSession,
    author: User,
    count: int,
    *,
    locales: tuple[Locale, ...] = (Locale.RU,),
) -> None:
    """Кладёт `count` опубликованных материалов с заданными языковыми версиями."""
    start = datetime(2020, 1, 1, tzinfo=UTC)
    posts: list[dict[str, object]] = []
    translations: list[dict[str, object]] = []
    for number in range(count):
        post_id = uuid4()
        posts.append(
            {
                "id": post_id,
                "slug": f"scale-{number}",
                "status": PostStatus.PUBLISHED,
                "author_id": author.id,
                "is_indexable": True,
                # Разные секунды публикации: так порядок выборки задан данными,
                # а не разрывом ничьей по идентификатору.
                "published_at": start + timedelta(seconds=number),
                "word_count": 100,
                "reading_time_minutes": 1,
                "code_block_count": 0,
                "math_block_count": 0,
                "image_count": 0,
                "difficulty": 3,
            },
        )
        translations.extend(
            {
                "id": uuid4(),
                "post_id": post_id,
                "locale": locale,
                # Адрес языковой версии: у русской он совпадает с адресом
                # материала, у английской свой — как на живом сайте.
                "slug": f"scale-{number}" if locale == Locale.RU else f"scale-{number}-en",
                "title": f"Материал {number}",
                "lead": "Лид",
                "body_md": "Текст",
                "body_html": "<p>Текст</p>",
            }
            for locale in locales
        )
    for offset in range(0, len(posts), BATCH):
        await session.execute(insert(Post), posts[offset : offset + BATCH])
    for offset in range(0, len(translations), BATCH):
        await session.execute(insert(PostTranslation), translations[offset : offset + BATCH])
    await session.flush()
    # Статистику приходится собирать вручную: тест живёт в незакоммиченной
    # транзакции, autovacuum её строк не видит, и планировщик считает таблицы
    # пустыми. Без ANALYZE он выбирает вложенный цикл на пятьдесят тысяч строк
    # против пятидесяти тысяч, и измеряется эта патология, а не карта сайта.
    # В проде статистика есть всегда, поэтому честное сравнение — со статистикой.
    await session.execute(text("ANALYZE posts, post_translations"))


async def collect(session: AsyncSession) -> tuple[list[str], list[str], list[int]]:
    """Адреса из индекса, все `<loc>` всех шардов и размер каждого шарда."""
    service = SeoService(session)
    index = fromstring(await service.sitemap_index())
    listed = [node.text or "" for node in index.iter(f"{SM}loc")]

    urls: list[str] = []
    sizes: list[int] = []
    for section, number in await service.shards():
        body = await service.sitemap(section, number)
        assert body is not None, f"индекс перечисляет {shard_path(section, number)}, а его нет"
        shard = fromstring(body)
        found = [node.text or "" for node in shard.iter(f"{SM}loc")]
        urls.extend(found)
        sizes.append(len(found))
    return listed, urls, sizes


def post_urls(urls: list[str]) -> list[str]:
    """Только адреса материалов: страницы и таксономия шардируются отдельно."""
    return [url for url in urls if "/blog/scale-" in url]


async def test_small_blog_stays_one_shard(session: AsyncSession, author: User) -> None:
    """Двадцать один материал — один шард и ровно двадцать один адрес."""
    await seed(session, author, 21)
    listed, urls, _ = await collect(session)

    assert sum(1 for url in listed if "sitemap-posts" in url) == 1
    assert len(post_urls(urls)) == 21


async def test_thousand_posts_stay_one_shard(session: AsyncSession, author: User) -> None:
    """Тысяча материалов всё ещё помещается в один файл."""
    await seed(session, author, 1_000)
    listed, urls, _ = await collect(session)

    assert sum(1 for url in listed if "sitemap-posts" in url) == 1
    assert len(post_urls(urls)) == 1_000


@pytest.mark.slow
async def test_over_protocol_limit_splits_into_shards(
    session: AsyncSession,
    author: User,
) -> None:
    """50 001 материал: шардов больше одного, и ни один адрес не потерян."""
    await seed(session, author, MAX_URLS_PER_SITEMAP + 1)
    listed, urls, sizes = await collect(session)

    posts = post_urls(urls)
    assert sum(1 for url in listed if "sitemap-posts" in url) > 1
    assert len(posts) == MAX_URLS_PER_SITEMAP + 1, "часть материалов пропала при разбиении"
    assert len(set(posts)) == len(posts), "материал попал больше чем в один шард"
    assert max(sizes) <= MAX_URLS_PER_SITEMAP, "шард превышает лимит протокола"


@pytest.mark.slow
async def test_limit_counts_urls_not_posts(
    session: AsyncSession,
    author: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Две локали: лимит считает выведенные `<url>`, а не строки выборки.

    Пятьдесят тысяч материалов проходят проверку «строк не больше пятидесяти
    тысяч» и дают сто тысяч адресов. Это и есть второй дефект C-03: считался
    не тот объект.
    """
    from app.core.config import settings  # noqa: PLC0415 — подмена настройки в тесте

    monkeypatch.setattr(settings, "enabled_locales", (Locale.RU, Locale.EN))
    await seed(session, author, MAX_URLS_PER_SITEMAP, locales=(Locale.RU, Locale.EN))
    listed, urls, sizes = await collect(session)

    posts = post_urls(urls)
    assert sum(1 for url in listed if "sitemap-posts" in url) > 1
    assert len(posts) == MAX_URLS_PER_SITEMAP * 2, "не все языковые версии попали в карту"
    assert len(set(posts)) == len(posts)
    assert max(sizes) <= MAX_URLS_PER_SITEMAP, "шард превышает лимит протокола"


def test_shard_addresses_round_trip() -> None:
    """Первый шард сохраняет исторический адрес, остальные получают номер."""
    assert shard_path("posts", 1) == "/sitemap-posts.xml"
    assert shard_path("posts", 2) == "/sitemap-posts-2.xml"
    assert parse_shard("posts") == ("posts", 1)
    assert parse_shard("posts-2") == ("posts", 2)


@pytest.mark.parametrize(
    "raw",
    ["unknown", "posts-0", "posts-", "-2", "Posts", "posts-2-3", "posts-999999"],
)
def test_unknown_shard_is_rejected(raw: str) -> None:
    """Шаблон маршрута не должен превращаться в 200 на произвольный адрес."""
    assert parse_shard(raw) is None


async def test_missing_shard_has_no_body(session: AsyncSession, author: User) -> None:
    """За последним шардом карты нет: адрес обязан отвечать 404, а не пустым XML."""
    await seed(session, author, 3)
    assert await SeoService(session).sitemap("posts", 2) is None


def test_entries_per_shard_divides_by_locales(monkeypatch: pytest.MonkeyPatch) -> None:
    """Потолок строк выборки уменьшается ровно во столько раз, сколько локалей."""
    from app.core.config import settings  # noqa: PLC0415 — подмена настройки в тесте

    monkeypatch.setattr(settings, "enabled_locales", [Locale.RU])
    assert entries_per_shard() == MAX_URLS_PER_SITEMAP
    monkeypatch.setattr(settings, "enabled_locales", [Locale.RU, Locale.EN])
    assert entries_per_shard() == MAX_URLS_PER_SITEMAP // 2
