"""Публикация материала: стабильность адресов и история редиректов."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.features.posts.editing import PostEditor
from app.features.posts.schemas import PostUpdate
from app.features.posts.service import PostService
from app.models import User
from app.shared.enums import PostStatus
from tests.post_publishing.publishing_forms import _payload, _translation


async def test_renamed_article_keeps_its_old_address_alive(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    posts = PostEditor(session)
    created = await posts.create(
        _payload("Ложная сезонность", status=PostStatus.PUBLISHED),
        editor,
    )

    await posts.update(created.id, PostUpdate(slug="seasonality"), editor)

    assert await PostService(session).current_slug("lozhnaya-sezonnost") == "seasonality"


async def test_redirects_never_chain(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Сколько бы раз адрес ни менялся, прыжок остаётся один."""
    posts = PostEditor(session)
    created = await posts.create(_payload("Первый", status=PostStatus.PUBLISHED), editor)
    await posts.update(created.id, PostUpdate(slug="second"), editor)

    await posts.update(created.id, PostUpdate(slug="third"), editor)

    service = PostService(session)
    assert await service.current_slug("pervyy") == "third"
    assert await service.current_slug("second") == "third"


async def test_published_article_does_not_move_when_its_title_is_fixed(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Опечатку в заголовке правят и после публикации — ссылка не должна страдать."""
    posts = PostEditor(session)
    created = await posts.create(
        _payload("Ложная сезоность", status=PostStatus.PUBLISHED),
        editor,
    )

    updated = await posts.update(
        created.id,
        PostUpdate(translations=[_translation("Ложная сезонность")]),
        editor,
    )

    assert updated.slug == created.slug


async def test_draft_address_follows_its_title(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Пока материал не опубликован, ссылок на него нет и адрес свободен."""
    posts = PostEditor(session)
    created = await posts.create(_payload("Черновик"), editor)

    updated = await posts.update(
        created.id,
        PostUpdate(translations=[_translation("Ложная сезонность")]),
        editor,
    )

    assert updated.slug == "lozhnaya-sezonnost"


async def test_retired_address_cannot_be_reused(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Иначе старая ссылка начала бы вести не туда, куда обещала."""
    posts = PostEditor(session)
    created = await posts.create(
        _payload("Ложная сезонность", status=PostStatus.PUBLISHED),
        editor,
    )
    await posts.update(created.id, PostUpdate(slug="seasonality"), editor)

    fresh = await posts.create(_payload("Ложная сезонность"), editor)

    assert fresh.slug == "lozhnaya-sezonnost-2"


async def test_unknown_address_has_no_redirect(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await PostService(session).current_slug("nikogda-ne-bylo")
