"""Модерация комментариев: вердикт проверки и что с ним делается."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ContentRejectedError
from app.features.comments.moderation import UNCHECKED_NOTE
from app.features.comments.schemas import CommentCreate
from app.features.comments.service import CommentService
from app.models import User
from app.shared.enums import ModerationStatus
from tests.comment_moderation.conftest import comments_count
from tests.conftest import make_post
from tests.moderation_fakes import ALLOWS, BLOCKS, UNAVAILABLE, StubGuard


async def test_clean_comment_is_published_immediately(
    session: AsyncSession,
    author: User,
) -> None:
    """Ради этого модерация и автоматическая: ручного шага между ними нет."""
    post = await make_post(session, author, slug="clean", title_ru="Чисто")
    service = CommentService(session)

    comment = await service.create(
        post.id,
        CommentCreate(body_md="Спасибо, отличный разбор градиентного спуска."),
        author,
        StubGuard(ALLOWS),
    )

    assert comment.status == ModerationStatus.APPROVED
    roots, total = await service.tree(post.id)
    assert [row.id for row in roots] == [comment.id]
    assert total == 1


async def test_violation_is_rejected_with_a_reason(
    session: AsyncSession,
    author: User,
) -> None:
    post = await make_post(session, author, slug="dirty", title_ru="Грязно")

    with pytest.raises(ContentRejectedError) as failure:
        await CommentService(session).create(
            post.id,
            CommentCreate(body_md="текст с руганью"),
            author,
            StubGuard(BLOCKS),
        )

    assert "нецензурная лексика" in failure.value.message
    assert failure.value.code == "content_rejected"


async def test_rejected_comment_is_not_stored(session: AsyncSession, author: User) -> None:
    """Отклонённый текст не должен лежать в базе даже как скрытый."""
    post = await make_post(session, author, slug="nostore", title_ru="Не хранить")
    before = await comments_count(session)

    with pytest.raises(ContentRejectedError):
        await CommentService(session).create(
            post.id,
            CommentCreate(body_md="текст с руганью"),
            author,
            StubGuard(BLOCKS),
        )

    assert await comments_count(session) == before


async def test_unavailable_guard_marks_the_comment_for_a_human(
    session: AsyncSession,
    author: User,
) -> None:
    """Непроверенный комментарий сам не публикуется: он ждёт модератора."""
    post = await make_post(session, author, slug="fallback", title_ru="Фолбэк")

    comment = await CommentService(session).create(
        post.id,
        CommentCreate(body_md="Обычный содержательный комментарий по теме статьи."),
        author,
        StubGuard(UNAVAILABLE),
    )

    assert comment.status == ModerationStatus.PENDING
    assert comment.ai_verdict == UNCHECKED_NOTE


async def test_unavailable_guard_still_rejects_obvious_spam(
    session: AsyncSession,
    author: User,
) -> None:
    """Без модели решают эвристики, и решают строго."""
    post = await make_post(session, author, slug="spam", title_ru="Спам")

    with pytest.raises(ContentRejectedError) as failure:
        await CommentService(session).create(
            post.id,
            CommentCreate(
                body_md="Заработок без вложений! Пиши в личку, гарантирую доход, промокод внутри",
            ),
            author,
            StubGuard(UNAVAILABLE),
        )

    assert "рекламу" in failure.value.message
