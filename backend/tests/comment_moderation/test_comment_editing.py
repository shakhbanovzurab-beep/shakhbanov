"""Модерация комментариев: правка и удаление."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ContentRejectedError, PermissionDeniedError
from app.features.comments.models import Comment
from app.features.comments.schemas import CommentCreate, CommentUpdate
from app.features.comments.service import CommentService
from app.features.comments.service.rules import EDIT_WINDOW
from app.models import User
from tests.conftest import make_post
from tests.moderation_fakes import ALLOWS, BLOCKS, StubGuard


async def test_author_can_edit_within_the_window(
    session: AsyncSession,
    author: User,
) -> None:
    post = await make_post(session, author, slug="edit", title_ru="Правка")
    service = CommentService(session)
    comment = await service.create(
        post.id,
        CommentCreate(body_md="Первая редакция"),
        author,
        StubGuard(ALLOWS),
    )

    edited = await service.update(
        comment.id,
        CommentUpdate(body_md="Вторая редакция"),
        author,
        StubGuard(ALLOWS),
    )

    assert edited.body_md == "Вторая редакция"
    assert "Вторая редакция" in edited.body_html


async def test_edit_goes_through_moderation_too(
    session: AsyncSession,
    author: User,
) -> None:
    """Иначе безобидный текст можно было бы опубликовать и переписать."""
    post = await make_post(session, author, slug="edit-bad", title_ru="Правка с руганью")
    service = CommentService(session)
    comment = await service.create(
        post.id,
        CommentCreate(body_md="Нормальный текст"),
        author,
        StubGuard(ALLOWS),
    )

    with pytest.raises(ContentRejectedError):
        await service.update(
            comment.id,
            CommentUpdate(body_md="текст с руганью"),
            author,
            StubGuard(BLOCKS),
        )

    await session.refresh(comment)
    assert comment.body_md == "Нормальный текст"


async def test_edit_window_closes(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="late", title_ru="Поздно")
    service = CommentService(session)
    comment = await service.create(
        post.id,
        CommentCreate(body_md="Давний комментарий"),
        author,
        StubGuard(ALLOWS),
    )
    comment.created_at = datetime.now(UTC) - EDIT_WINDOW - timedelta(minutes=1)
    await session.commit()

    with pytest.raises(ConflictError) as failure:
        await service.update(
            comment.id,
            CommentUpdate(body_md="Поздняя правка"),
            author,
            StubGuard(ALLOWS),
        )

    assert failure.value.code == "edit_window_closed"


async def test_someone_elses_comment_cannot_be_touched(
    session: AsyncSession,
    author: User,
) -> None:
    post = await make_post(session, author, slug="foreign", title_ru="Чужой")
    service = CommentService(session)
    comment = await service.create(
        post.id,
        CommentCreate(body_md="Мой комментарий"),
        author,
        StubGuard(ALLOWS),
    )
    stranger = User(email="who@example.com", display_name="Чужак", slug="whoever")
    session.add(stranger)
    await session.commit()

    with pytest.raises(PermissionDeniedError):
        await service.remove(comment.id, stranger)


async def test_comment_without_replies_is_removed_entirely(
    session: AsyncSession,
    author: User,
) -> None:
    post = await make_post(session, author, slug="drop", title_ru="Удаление")
    service = CommentService(session)
    comment = await service.create(
        post.id,
        CommentCreate(body_md="Передумал"),
        author,
        StubGuard(ALLOWS),
    )

    await service.remove(comment.id, author)

    assert await session.get(Comment, comment.id) is None


async def test_own_comment_can_be_removed_after_the_edit_window(
    session: AsyncSession,
    author: User,
) -> None:
    """Окно правки держит текст, а не право забрать своё слово.

    Править запрещено, чтобы под уже отвеченной репликой не появился другой
    текст. К удалению это не относится: разговор под удалённым не рассыпается,
    на его месте остаётся заглушка.
    """
    post = await make_post(session, author, slug="late-drop", title_ru="Позднее удаление")
    service = CommentService(session)
    comment = await service.create(
        post.id,
        CommentCreate(body_md="Давно написано"),
        author,
        StubGuard(ALLOWS),
    )
    comment.created_at = datetime.now(UTC) - EDIT_WINDOW - timedelta(minutes=1)
    await session.commit()

    await service.remove(comment.id, author)

    assert await session.get(Comment, comment.id) is None


async def test_comment_with_replies_leaves_a_placeholder(
    session: AsyncSession,
    author: User,
) -> None:
    """Снести свою реплику вместе с чужими ответами автор не вправе."""
    post = await make_post(session, author, slug="thread", title_ru="Ветка")
    service = CommentService(session)
    parent = await service.create(
        post.id,
        CommentCreate(body_md="Вопрос"),
        author,
        StubGuard(ALLOWS),
    )
    reply = await service.create(
        post.id,
        CommentCreate(body_md="Ответ другого читателя", parent_id=parent.id),
        author,
        StubGuard(ALLOWS),
    )

    await service.remove(parent.id, author)

    await session.refresh(parent)
    assert parent.body_md == ""
    assert "удалён" in parent.body_html
    assert await session.get(Comment, reply.id) is not None


async def test_edit_flag_is_reported_to_the_viewer(
    session: AsyncSession,
    author: User,
) -> None:
    """Правило окна живёт на бэкенде: клиент только читает признак."""
    post = await make_post(session, author, slug="flags", title_ru="Признаки")
    service = CommentService(session)
    comment = await service.create(
        post.id,
        CommentCreate(body_md="Свежий комментарий"),
        author,
        StubGuard(ALLOWS),
    )

    roots, _ = await service.tree(post.id, author.id)
    mine = roots[0]
    others, _ = await service.tree(post.id, None)
    stranger = others[0]

    assert mine.id == comment.id
    assert mine.is_mine
    assert mine.can_edit
    assert not stranger.is_mine
    assert not stranger.can_edit
