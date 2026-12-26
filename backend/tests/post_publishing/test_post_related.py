"""Публикация материала: перелинковка."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.features.posts.service import PostService
from app.models import Category, Tag, User
from app.shared.enums import Locale
from tests.conftest import make_post


async def test_related_prefers_shared_tags(
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    stl = Tag(slug="stl", name_ru="STL", name_en="STL")
    session.add(stl)
    await session.commit()
    await make_post(session, author, slug="anchor", title_ru="Опора", tags=[stl])
    await make_post(session, author, slug="same-tag", title_ru="Тот же тег", tags=[stl])
    await make_post(
        session,
        author,
        slug="same-section",
        title_ru="Тот же раздел",
        category=category,
    )

    related = await PostService(session).related("anchor", Locale.RU)

    slugs = [item.slug for item in related]
    assert slugs[0] == "same-tag"
    assert "anchor" not in slugs


async def test_related_falls_back_to_the_same_section(
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    await make_post(session, author, slug="anchor", title_ru="Опора", category=category)
    await make_post(session, author, slug="neighbour", title_ru="Сосед", category=category)
    await make_post(session, author, slug="stranger", title_ru="Чужой")

    related = await PostService(session).related("anchor", Locale.RU)

    slugs = [item.slug for item in related]
    assert slugs[0] == "neighbour"


async def test_related_is_missing_for_unknown_article(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await PostService(session).related("нет-такого", Locale.RU)
