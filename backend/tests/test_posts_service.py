"""Логика сервиса материалов: прогресс чтения, локали и рекомендации по id."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.features.posts.schemas import PostListFilters, ReadingProgressWrite
from app.features.posts.service import PostService
from app.models import Category, User
from app.shared.enums import Locale, PostStatus
from tests.conftest import make_post


def progress(
    percent: float,
    scroll: float = 0.0,
    seconds: int = 60,
    anchor: str | None = None,
) -> ReadingProgressWrite:
    """Короткая фабрика отчёта о прогрессе."""
    return ReadingProgressWrite(
        percent=percent,
        scroll_depth=scroll,
        seconds_spent=seconds,
        anchor=anchor,
    )


async def test_progress_is_created_on_first_report(
    session: AsyncSession,
    author: User,
) -> None:
    post = await make_post(session, author, slug="p1", title_ru="Первый")
    service = PostService(session)

    saved = await service.save_progress(author.id, post.id, progress(0.4, 0.5, 120))

    assert saved.percent == pytest.approx(0.4)
    assert saved.max_scroll_depth == pytest.approx(0.5)
    assert saved.seconds_spent == 120
    assert saved.completed_at is None


async def test_progress_never_decreases(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="p2", title_ru="Второй")
    service = PostService(session)

    await service.save_progress(author.id, post.id, progress(0.8, 0.9))
    saved = await service.save_progress(author.id, post.id, progress(0.2, 0.1))

    assert saved.percent == pytest.approx(0.8)
    assert saved.max_scroll_depth == pytest.approx(0.9)


async def test_time_spent_accumulates(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="p3", title_ru="Третий")
    service = PostService(session)

    await service.save_progress(author.id, post.id, progress(0.1, seconds=30))
    saved = await service.save_progress(author.id, post.id, progress(0.2, seconds=45))

    assert saved.seconds_spent == 75


async def test_completion_is_marked_once(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="p4", title_ru="Четвёртый")
    service = PostService(session)

    first = await service.save_progress(author.id, post.id, progress(0.95))
    completed_at = first.completed_at
    assert completed_at is not None

    second = await service.save_progress(author.id, post.id, progress(1.0))
    assert second.completed_at == completed_at


async def test_continue_reading_skips_finished_and_untouched(
    session: AsyncSession,
    author: User,
) -> None:
    started = await make_post(session, author, slug="started", title_ru="Начатый")
    finished = await make_post(session, author, slug="finished", title_ru="Дочитанный")
    await make_post(session, author, slug="untouched", title_ru="Нетронутый")
    service = PostService(session)
    await service.save_progress(author.id, started.id, progress(0.5))
    await service.save_progress(author.id, finished.id, progress(1.0))

    items = await service.continue_reading(author.id, Locale.RU)

    assert [item.post.slug for item in items] == ["started"]


async def test_continue_reading_estimates_minutes_left(
    session: AsyncSession,
    author: User,
) -> None:
    body = "слово " * 1800  # около 10 минут чтения
    post = await make_post(session, author, slug="long-read", title_ru="Длинный", body_md=body)
    service = PostService(session)
    await service.save_progress(author.id, post.id, progress(0.5))

    item = (await service.continue_reading(author.id, Locale.RU))[0]

    assert item.minutes_left == pytest.approx(post.reading_time_minutes / 2, abs=1)
    assert item.minutes_left >= 1


async def test_progress_keeps_anchor_of_deepest_report(
    session: AsyncSession,
    author: User,
) -> None:
    """Возврат к началу за формулой не должен стирать точку возврата."""
    post = await make_post(session, author, slug="p5", title_ru="Пятый")
    service = PostService(session)

    await service.save_progress(author.id, post.id, progress(0.6, anchor="razdel"))
    saved = await service.save_progress(author.id, post.id, progress(0.1, anchor="vvedenie"))

    assert saved.anchor == "razdel"


async def test_progress_advances_anchor_with_depth(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="p6", title_ru="Шестой")
    service = PostService(session)

    await service.save_progress(author.id, post.id, progress(0.2, anchor="vvedenie"))
    saved = await service.save_progress(author.id, post.id, progress(0.7, anchor="razdel"))

    assert saved.anchor == "razdel"


async def test_continue_reading_returns_anchor(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="with-anchor", title_ru="С якорем")
    service = PostService(session)
    await service.save_progress(author.id, post.id, progress(0.5, anchor="razdel"))

    item = (await service.continue_reading(author.id, Locale.RU))[0]

    assert item.anchor == "razdel"


async def test_continue_reading_drops_anchor_alien_to_locale(
    session: AsyncSession,
    author: User,
) -> None:
    """Якорь принадлежит языковой версии: чужой открыл бы статью сверху молча."""
    post = await make_post(session, author, slug="two-locales", title_ru="Две", title_en="Two")
    service = PostService(session)
    await service.save_progress(author.id, post.id, progress(0.5, anchor="razdel"))

    item = (await service.continue_reading(author.id, Locale.EN))[0]

    assert item.anchor is None


async def test_cards_by_ids_preserve_requested_order(
    session: AsyncSession,
    author: User,
) -> None:
    first = await make_post(session, author, slug="a", title_ru="А")
    second = await make_post(session, author, slug="b", title_ru="Б")
    third = await make_post(session, author, slug="c", title_ru="В")
    service = PostService(session)

    cards = await service.cards_by_ids([third.id, first.id, second.id], Locale.RU)

    assert [card.slug for card in cards] == ["c", "a", "b"]


async def test_cards_by_ids_drops_unpublished(session: AsyncSession, author: User) -> None:
    published = await make_post(session, author, slug="live", title_ru="Живой")
    draft = await make_post(
        session,
        author,
        slug="hidden",
        title_ru="Скрытый",
        status=PostStatus.DRAFT,
    )
    service = PostService(session)

    cards = await service.cards_by_ids([draft.id, published.id], Locale.RU)

    assert [card.slug for card in cards] == ["live"]


async def test_cards_by_ids_handles_empty_input(session: AsyncSession) -> None:
    assert await PostService(session).cards_by_ids([], Locale.RU) == []


async def test_card_marks_recent_post_as_new(session: AsyncSession, author: User) -> None:
    fresh = await make_post(session, author, slug="fresh", title_ru="Свежий")
    old = await make_post(
        session,
        author,
        slug="old",
        title_ru="Старый",
        published_at=datetime.now(UTC) - timedelta(days=60),
    )
    service = PostService(session)

    assert service.to_card(fresh, Locale.RU).is_new
    assert not service.to_card(old, Locale.RU).is_new


async def test_card_translates_category_name(
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    post = await make_post(
        session, author, slug="cat", title_ru="С разделом", title_en="Sectioned", category=category
    )
    service = PostService(session)

    assert service.to_card(post, Locale.RU).category is not None
    ru = service.to_card(post, Locale.RU).category
    en = service.to_card(post, Locale.EN).category
    assert ru is not None
    assert en is not None
    assert ru.name == "СТАТИСТИКА"
    assert en.name == "STATISTICS"


async def test_get_detail_rejects_unknown_slug(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await PostService(session).get_detail("нет-такого", Locale.RU)


async def test_list_posts_returns_total_alongside_page(
    session: AsyncSession,
    author: User,
) -> None:
    for index in range(4):
        await make_post(
            session,
            author,
            slug=f"item-{index}",
            title_ru=f"Материал {index}",
            published_at=datetime.now(UTC) - timedelta(hours=index),
        )
    service = PostService(session)

    cards, total = await service.list_posts(PostListFilters(), Locale.RU, limit=2, offset=0)

    assert total == 4
    assert len(cards) == 2
    assert cards[0].slug == "item-0"
