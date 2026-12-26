"""Модерация комментариев: лимит длины."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ContentRejectedError
from app.features.comments.schemas import CommentCreate
from app.features.comments.service import CommentService
from app.models import User
from tests.comment_moderation.conftest import LIMIT
from tests.conftest import make_post
from tests.moderation_fakes import ALLOWS, StubGuard


async def test_comment_longer_than_the_limit_is_rejected(
    session: AsyncSession,
    author: User,
) -> None:
    post = await make_post(session, author, slug="long", title_ru="Длинно")

    with pytest.raises(ContentRejectedError) as failure:
        await CommentService(session).create(
            post.id,
            CommentCreate(body_md="я" * (LIMIT + 1)),
            author,
            StubGuard(ALLOWS),
        )

    assert failure.value.code == "comment_too_long"


async def test_comment_exactly_at_the_limit_is_accepted(
    session: AsyncSession,
    author: User,
) -> None:
    post = await make_post(session, author, slug="edge", title_ru="Ровно")

    comment = await CommentService(session).create(
        post.id,
        CommentCreate(body_md="я" * LIMIT),
        author,
        StubGuard(ALLOWS),
    )

    assert len(comment.body_md) == LIMIT


async def test_invisible_padding_does_not_smuggle_a_long_comment(
    session: AsyncSession,
    author: User,
) -> None:
    """Тысяча пробелов нулевой ширины лимит не расширяет и не занимает."""
    post = await make_post(session, author, slug="invisible", title_ru="Невидимки")
    padded = "коротко" + "\u200b" * (LIMIT * 2)

    comment = await CommentService(session).create(
        post.id,
        CommentCreate(body_md=padded),
        author,
        StubGuard(ALLOWS),
    )

    assert comment.body_md == "коротко"


async def test_combining_marks_cannot_inflate_a_comment(
    session: AsyncSession,
    author: User,
) -> None:
    """Залго из меток обрезается, а не проходит как текст в лимит."""
    post = await make_post(session, author, slug="zalgo", title_ru="Залго")

    comment = await CommentService(session).create(
        post.id,
        CommentCreate(body_md="а" + "\u0350" * 500),
        author,
        StubGuard(ALLOWS),
    )

    assert len(comment.body_md) < 10


async def test_comment_of_only_invisibles_is_refused(
    session: AsyncSession,
    author: User,
) -> None:
    post = await make_post(session, author, slug="void", title_ru="Пустота")

    with pytest.raises(Exception, match="пуст"):
        await CommentService(session).create(
            post.id,
            CommentCreate(body_md="\u200b\u00ad\u2066"),
            author,
            StubGuard(ALLOWS),
        )
