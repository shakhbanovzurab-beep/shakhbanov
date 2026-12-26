"""Полнотекстовый поиск, справочники и уведомления."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.notifications.service import NotificationService
from app.features.search.service import SearchService
from app.features.taxonomy.service import TaxonomyService
from app.models import Category, Series, Tag, User
from app.shared.enums import Locale, NotificationKind, PostStatus
from tests.conftest import make_post

API = "/api/v1"


# --- Поиск ---


async def test_search_finds_by_title(session: AsyncSession, author: User) -> None:
    await make_post(session, author, slug="svd", title_ru="SVD на пальцах")
    await make_post(session, author, slug="docker", title_ru="Docker для аналитика")

    found = await SearchService(session).search("SVD", Locale.RU)

    assert [hit.post.slug for hit in found.hits] == ["svd"]
    assert found.total == 1


async def test_search_matches_russian_word_forms(session: AsyncSession, author: User) -> None:
    """Морфология — то, ради чего используется словарь PostgreSQL."""
    await make_post(
        session,
        author,
        slug="seasonality",
        title_ru="Сезонность, которой нет",
        body_md="# Сезонность\n\nЛожные периодичности в рядах продаж.",
    )

    found = await SearchService(session).search("сезонности", Locale.RU)

    assert [hit.post.slug for hit in found.hits] == ["seasonality"]


async def test_search_ranks_title_above_body(session: AsyncSession, author: User) -> None:
    await make_post(
        session,
        author,
        slug="in-body",
        title_ru="Совсем другое",
        body_md="# Другое\n\nЗдесь упоминается энтропия один раз.",
    )
    await make_post(session, author, slug="in-title", title_ru="Энтропия на пальцах")

    found = await SearchService(session).search("энтропия", Locale.RU)

    assert found.hits[0].post.slug == "in-title"


async def test_search_ignores_drafts(session: AsyncSession, author: User) -> None:
    await make_post(
        session,
        author,
        slug="secret",
        title_ru="Секретная статистика",
        status=PostStatus.DRAFT,
    )

    assert (await SearchService(session).search("статистика", Locale.RU)).total == 0


async def test_search_on_empty_query_returns_nothing(session: AsyncSession) -> None:
    assert (await SearchService(session).search("   ", Locale.RU)).total == 0


async def test_search_vector_has_gin_index(session: AsyncSession) -> None:
    """Хранимый вектор без GIN-индекса бесполезен: поиск снова пойдёт сканом."""
    definition = await session.scalar(
        text(
            "select indexdef from pg_indexes where tablename = 'post_translations' "
            "and indexname = 'ix_post_translations_search_vector'",
        ),
    )

    assert definition is not None
    assert "gin" in definition.lower()


async def test_search_vector_follows_edits(session: AsyncSession, author: User) -> None:
    """Правка текста меняет вектор сама: столбец вычисляемый, кода для этого нет."""
    post = await make_post(
        session,
        author,
        slug="edited",
        title_ru="Правленый",
        body_md="# Тема\n\nЗдесь про энтропию.",
    )
    service = SearchService(session)
    assert (await service.search("энтропия", Locale.RU)).total == 1

    translation = post.translation(Locale.RU)
    assert translation is not None
    translation.body_md = "# Тема\n\nЗдесь про дисперсию."
    await session.commit()

    assert (await service.search("энтропия", Locale.RU)).total == 0
    assert (await service.search("дисперсия", Locale.RU)).total == 1


async def test_search_returns_snippet(session: AsyncSession, author: User) -> None:
    await make_post(session, author, slug="snip", title_ru="Со сниппетом")

    hit = (await SearchService(session).search("сниппетом", Locale.RU)).hits[0]

    assert hit.snippet
    assert hit.score > 0


async def test_palette_returns_actions_without_query(session: AsyncSession) -> None:
    palette = await SearchService(session).palette("", Locale.RU)

    assert {a.key for a in palette.actions} >= {"toggle_theme", "ask_leo"}
    assert palette.posts == []


async def test_palette_finds_posts_and_categories(
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    await make_post(
        session,
        author,
        slug="stat-post",
        title_ru="Статистика для аналитика",
        category=category,
    )

    palette = await SearchService(session).palette("статистика", Locale.RU)

    assert [p.slug for p in palette.posts] == ["stat-post"]
    assert palette.categories[0]["slug"] == "statistics"


async def test_search_endpoint_requires_query(client: AsyncClient) -> None:
    assert (await client.get(f"{API}/search/")).status_code == 422


# --- Справочники ---


async def test_categories_carry_post_counts(
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    await make_post(session, author, slug="a", title_ru="А", category=category)
    await make_post(session, author, slug="b", title_ru="Б", category=category)
    await make_post(
        session,
        author,
        slug="c",
        title_ru="В",
        category=category,
        status=PostStatus.DRAFT,
    )

    categories = await TaxonomyService(session).categories(Locale.RU)

    assert categories[0].post_count == 2


async def test_categories_are_localised(session: AsyncSession, category: Category) -> None:
    service = TaxonomyService(session)

    ru = await service.categories(Locale.RU)
    en = await service.categories(Locale.EN)

    assert ru[0].name == "СТАТИСТИКА"
    assert en[0].name == "STATISTICS"


async def test_tags_are_sorted_by_usage(session: AsyncSession, author: User) -> None:
    popular = Tag(slug="python", name_ru="PYTHON", name_en="PYTHON")
    rare = Tag(slug="rare", name_ru="РЕДКИЙ", name_en="RARE")
    session.add_all([popular, rare])
    await session.commit()
    await make_post(session, author, slug="one", title_ru="Один", tags=[popular])
    await make_post(session, author, slug="two", title_ru="Два", tags=[popular, rare])

    tags = await TaxonomyService(session).tags(Locale.RU)

    assert [t.slug for t in tags] == ["python", "rare"]
    assert tags[0].post_count == 2


async def test_series_report_post_counts(
    session: AsyncSession,
    author: User,
    series: Series,
) -> None:
    await make_post(session, author, slug="p1", title_ru="Часть 1", series=series)
    await make_post(session, author, slug="p2", title_ru="Часть 2", series=series)

    rows = await TaxonomyService(session).series(Locale.RU)

    assert rows[0].post_count == 2
    assert rows[0].title == "Временные ряды с нуля"


async def test_taxonomy_endpoints_are_public(client: AsyncClient) -> None:
    for path in ("categories", "tags", "series"):
        assert (await client.get(f"{API}/taxonomy/{path}")).status_code == 200


# --- Уведомления ---


async def test_notification_starts_unread(session: AsyncSession, author: User) -> None:
    service = NotificationService(session)
    await service.notify(author.id, NotificationKind.COMMENT_REPLY)

    assert await service.unread_count(author.id) == 1


async def test_mark_all_read_clears_badge(session: AsyncSession, author: User) -> None:
    service = NotificationService(session)
    for index in range(3):
        await service.notify(
            author.id,
            NotificationKind.COMMENT_LIKE,
            dedupe_key=f"like:{index}",
        )

    cleared = await service.mark_all_read(author.id)

    assert cleared.unread == 0
    assert await service.unread_count(author.id) == 0


async def test_the_same_event_notifies_once(session: AsyncSession, author: User) -> None:
    """Ключ разового события делает вставку идемпотентной.

    Голос снимают и ставят заново, событие из очереди приходит дважды, два
    запроса встречаются в одну миллисекунду — ни один из этих случаев не
    должен звонить читателю второй раз.
    """
    service = NotificationService(session)

    first = await service.notify(
        author.id,
        NotificationKind.COMMENT_LIKE,
        dedupe_key="like:same",
    )
    second = await service.notify(
        author.id,
        NotificationKind.COMMENT_LIKE,
        dedupe_key="like:same",
    )

    assert first is True
    assert second is False
    assert await service.unread_count(author.id) == 1


async def test_notifications_are_localised(session: AsyncSession, author: User) -> None:
    service = NotificationService(session)
    await service.notify(author.id, NotificationKind.COMMENT_REPLY)

    ru = await service.feed(author.id, Locale.RU)
    en = await service.feed(author.id, Locale.EN)

    assert ru.items[0].title == "ответил на ваш комментарий"
    assert en.items[0].title == "replied to your comment"


async def test_notification_links_to_post(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="linked", title_ru="Связанный")
    service = NotificationService(session)
    await service.notify(author.id, NotificationKind.NEW_POST_IN_SERIES, post_id=post.id)

    page = await service.feed(author.id, Locale.RU)

    assert page.items[0].post_slug == "linked"
    assert page.items[0].post_title == "Связанный"
    # Новый материал ведёт на саму статью: обсуждения под ним ещё нет.
    assert page.items[0].url == "/blog/linked"


async def test_feed_pages_by_cursor(session: AsyncSession, author: User) -> None:
    """Курсор доводит до конца ленты и не повторяет строк."""
    service = NotificationService(session)
    for index in range(5):
        await service.notify(
            author.id,
            NotificationKind.ACCOUNT,
            dedupe_key=f"account:{index}",
        )

    first = await service.feed(author.id, Locale.RU, limit=2)
    second = await service.feed(author.id, Locale.RU, limit=2, cursor=first.next_cursor)
    third = await service.feed(author.id, Locale.RU, limit=2, cursor=second.next_cursor)

    seen = [item.id for item in (*first.items, *second.items, *third.items)]
    assert len(seen) == 5
    assert len(set(seen)) == 5
    assert third.next_cursor is None


async def test_only_read_notifications_are_purged(session: AsyncSession, author: User) -> None:
    """Уборка не трогает непрочитанное.

    Непрочитанное уведомление ждёт читателя, сколько бы тот ни отсутствовал:
    «пришёл из отпуска, а ответов нет» — ровно та потеря, ради которой кабинет
    и заводят.
    """
    service = NotificationService(session)
    await service.notify(author.id, NotificationKind.ACCOUNT, dedupe_key="old")
    await service.mark_all_read(author.id)
    await service.notify(author.id, NotificationKind.COMMENT_REPLY, dedupe_key="fresh")

    removed = await service.purge_read(datetime.now(UTC) + timedelta(days=1))

    assert removed == 1
    assert await service.unread_count(author.id) == 1


async def test_notifications_require_authentication(client: AsyncClient) -> None:
    assert (await client.get(f"{API}/notifications/")).status_code == 401
