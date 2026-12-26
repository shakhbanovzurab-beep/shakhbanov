"""Вовлечённость: избранное и реакции."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.features.favorites.service import FavoriteService
from app.features.reactions.service import ReactionService
from app.models import User
from app.models import User as UserModel
from app.shared.enums import Locale, PostStatus
from tests.conftest import make_post
from tests.engagement_api.conftest import API


async def test_favorite_is_idempotent(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="fav", title_ru="Избранное")
    service = FavoriteService(session)

    assert await service.add(author.id, post.id) is True
    assert await service.add(author.id, post.id) is False
    assert await service.is_favorite(author.id, post.id)


async def test_unfavorite_removes_only_once(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="fav2", title_ru="Избранное 2")
    service = FavoriteService(session)
    await service.add(author.id, post.id)

    assert await service.remove(author.id, post.id) is True
    assert await service.remove(author.id, post.id) is False


async def test_cannot_favorite_a_draft(session: AsyncSession, author: User) -> None:
    draft = await make_post(
        session,
        author,
        slug="draft",
        title_ru="Черновик",
        status=PostStatus.DRAFT,
    )

    with pytest.raises(NotFoundError):
        await FavoriteService(session).add(author.id, draft.id)


async def test_favorites_are_listed_newest_first(session: AsyncSession, author: User) -> None:
    first = await make_post(session, author, slug="one", title_ru="Первый")
    second = await make_post(session, author, slug="two", title_ru="Второй")
    service = FavoriteService(session)
    await service.add(author.id, first.id)
    await service.add(author.id, second.id)

    page = await service.list_items(author.id, Locale.RU, limit=10)

    assert await service.count(author.id) == 2
    assert [item.post.slug for item in page.items if item.post] == ["two", "one"]
    assert page.next_cursor is None


async def test_favorites_require_authentication(client: AsyncClient) -> None:
    assert (await client.get(f"{API}/favorites/")).status_code == 401


# --- Реакции ---


async def test_reaction_is_set_and_toggled_off(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="react", title_ru="С реакцией")
    service = ReactionService(session)

    assert await service.toggle(author.id, post.id, "🔥") == ["🔥"]
    assert await service.toggle(author.id, post.id, "🔥") == []
    assert await service.my_reactions(author.id, post.id) == []


async def test_reader_keeps_several_different_reactions(
    session: AsyncSession,
    author: User,
) -> None:
    """Реакции независимы: новая не подменяет прежнюю."""
    post = await make_post(session, author, slug="react2", title_ru="Несколько реакций")
    service = ReactionService(session)

    await service.toggle(author.id, post.id, "🔥")
    await service.toggle(author.id, post.id, "🤯")

    assert await service.my_reactions(author.id, post.id) == ["🔥", "🤯"]
    assert await service.counts(post.id) == {"🔥": 1, "🤯": 1}


async def test_one_reaction_per_emoji(session: AsyncSession, author: User) -> None:
    """Один и тот же смайл дважды не считается: второе нажатие его снимает."""
    post = await make_post(session, author, slug="react2b", title_ru="Один смайл")
    service = ReactionService(session)

    await service.toggle(author.id, post.id, "🔥")
    await service.toggle(author.id, post.id, "❤️")
    await service.toggle(author.id, post.id, "🔥")

    assert await service.my_reactions(author.id, post.id) == ["❤️"]
    assert await service.counts(post.id) == {"❤️": 1}


async def test_text_is_not_accepted_as_reaction(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="react3", title_ru="Не эмодзи")

    with pytest.raises(ConflictError):
        await ReactionService(session).toggle(author.id, post.id, "круто")


async def test_reaction_counts_group_by_emoji(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="react4", title_ru="Счётчики")
    other = UserModel(email="other@example.com", display_name="Другой", slug="drugoi")
    session.add(other)
    await session.commit()
    service = ReactionService(session)

    await service.toggle(author.id, post.id, "🔥")
    await service.toggle(other.id, post.id, "🔥")

    assert await service.counts(post.id) == {"🔥": 2}
