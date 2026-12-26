"""Публикация материала: адрес материала."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.features.posts.editing import PostEditor
from app.features.posts.schemas import PostCreate
from app.models import User
from app.shared.enums import Locale
from tests.post_publishing.publishing_forms import _payload, _translation


async def test_russian_title_becomes_a_transliterated_address(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    post = await PostEditor(session).create(_payload("Градиентный спуск"), editor)

    assert post.slug == "gradientnyy-spusk"


async def test_english_only_post_gets_an_english_address(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    post = await PostEditor(session).create(
        _payload("Gradient descent explained", Locale.EN),
        editor,
    )

    assert post.slug == "gradient-descent-explained"


async def test_bilingual_post_is_addressed_by_its_russian_title(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Сайт живёт на русском: адрес читается в первую очередь по-русски."""
    payload = PostCreate(
        translations=[
            _translation("Gradient descent", Locale.EN),
            _translation("Градиентный спуск", Locale.RU),
        ],
    )

    post = await PostEditor(session).create(payload, editor)

    assert post.slug == "gradientnyy-spusk"


async def test_colliding_titles_get_numbered_addresses(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    posts = PostEditor(session)
    await posts.create(_payload("Ложная сезонность"), editor)

    second = await posts.create(_payload("Ложная сезонность"), editor)

    assert second.slug == "lozhnaya-sezonnost-2"


async def test_manual_address_is_never_silently_renamed(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Занятый адрес, введённый руками, — ошибка формы, а не повод для номера."""
    posts = PostEditor(session)
    await posts.create(_payload("Первый", slug="stl"), editor)

    with pytest.raises(ConflictError):
        await posts.create(_payload("Второй", slug="stl"), editor)


async def test_unknown_tag_is_rejected(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    with pytest.raises(NotFoundError):
        await PostEditor(session).create(
            _payload("С чужим тегом", tag_ids=[author.id]),
            editor,
        )
