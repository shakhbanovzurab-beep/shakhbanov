"""Обсуждение принадлежит языковой версии материала."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.features.comments.schemas import CommentCreate
from app.features.comments.service import CommentService
from app.models import User
from app.shared.enums import Locale, ModerationStatus
from tests.locale_boundary.conftest import Catalogue


async def test_russian_reply_is_not_shown_under_english_version(
    session: AsyncSession, author: User, catalogue: Catalogue
) -> None:
    service = CommentService(session)
    comment = await service.create(
        catalogue.bilingual.id, CommentCreate(body_md="Отличный разбор"), author
    )
    comment.status = ModerationStatus.APPROVED
    await session.commit()

    russian, _ = await service.tree(catalogue.bilingual.id, locale=Locale.RU)
    english, total = await service.tree(catalogue.bilingual.id, locale=Locale.EN)

    assert [item.id for item in russian] == [comment.id]
    assert english == []
    assert total == 0


async def test_no_english_discussion_without_english_version(
    session: AsyncSession, author: User, catalogue: Catalogue
) -> None:
    """Обсуждать на /en нечего, пока у материала нет английской версии."""
    with pytest.raises(NotFoundError):
        await CommentService(session).create(
            catalogue.russian_only.id,
            CommentCreate(body_md="Great"),
            author,
            locale=Locale.EN,
        )
