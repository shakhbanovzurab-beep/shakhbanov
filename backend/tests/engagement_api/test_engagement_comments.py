"""Вовлечённость: комментарии, голоса и очередь модерации."""

from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, PermissionDeniedError
from app.features.comments.moderation import UNCHECKED_NOTE
from app.features.comments.schemas import CommentCreate, VoteResult
from app.features.comments.service import CommentService
from app.features.comments.service.rules import MAX_DEPTH
from app.models import User
from app.models import User as UserModel
from app.shared.enums import ModerationStatus
from tests.conftest import as_user, make_post
from tests.engagement_api.conftest import API
from tests.moderation_fakes import ALLOWS, UNAVAILABLE, StubGuard


async def test_comment_enters_premoderation(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="discussed", title_ru="Обсуждаемый")

    comment = await CommentService(session).create(
        post.id,
        CommentCreate(body_md="Содержательный вопрос по статье, например про поправку."),
        author,
    )

    assert comment.status == ModerationStatus.PENDING
    assert await CommentService(session).count_approved(post.id) == 0


async def test_heuristic_scores_do_not_override_the_model(
    session: AsyncSession,
    author: User,
) -> None:
    """Решает модель: эвристики только оставляют свои оценки в строке.

    У счётчика рекламных маркеров слишком много ложных срабатываний, чтобы им
    задерживать публикацию. Оценки хранятся для разбора жалоб и для того,
    чтобы было видно, на чём он ошибается.
    """
    post = await make_post(session, author, slug="spammed", title_ru="Спам")

    comment = await CommentService(session).create(
        post.id,
        CommentCreate(body_md="Курс по питону, пишите в личку, дешево и без вложений"),
        author,
        StubGuard(ALLOWS),
    )

    assert comment.status == ModerationStatus.APPROVED
    assert comment.ai_spam_score is not None
    assert comment.ai_spam_score >= 0.7


async def test_reply_depth_is_capped(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="deep", title_ru="Глубокий")
    service = CommentService(session)
    parent_id = None
    for _ in range(MAX_DEPTH + 1):
        comment = await service.create(
            post.id,
            CommentCreate(body_md="Ответ в ветке", parent_id=parent_id),
            author,
        )
        parent_id = comment.id

    with pytest.raises(ConflictError):
        await service.create(
            post.id,
            CommentCreate(body_md="Слишком глубоко", parent_id=parent_id),
            author,
        )


async def test_approved_comments_form_a_tree(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    post = await make_post(session, author, slug="tree", title_ru="Дерево")
    service = CommentService(session)
    root = await service.create(post.id, CommentCreate(body_md="Корень"), author)
    reply = await service.create(
        post.id,
        CommentCreate(body_md="Ответ", parent_id=root.id),
        author,
    )
    for comment in (root, reply):
        await service.moderate(comment.id, ModerationStatus.APPROVED, editor)

    roots, total = await service.tree(post.id, author.id)

    assert total == 1
    assert len(roots) == 1
    assert len(roots[0].replies) == 1
    assert roots[0].replies[0].body_html.strip().startswith("<p>Ответ")


async def test_comment_page_is_bounded(session: AsyncSession, author: User, editor: User) -> None:
    """Ответ ограничен страницей, а не размером самой обсуждаемой статьи.

    Дерево выбиралось целиком, с оговоркой в коде «комментариев под материалом
    десятки, а не тысячи». У публикующей платформы это предположение живёт до
    первой удачной статьи, а при анонимной отправке без лимита его можно было
    и создать намеренно.
    """
    post = await make_post(session, author, slug="crowded", title_ru="Многолюдный")
    service = CommentService(session)
    for index in range(5):
        comment = await service.create(post.id, CommentCreate(body_md=f"Реплика {index}"), author)
        await service.moderate(comment.id, ModerationStatus.APPROVED, editor)

    first, total = await service.tree(post.id, limit=2)
    second, _ = await service.tree(post.id, limit=2, offset=2)

    assert total == 5
    assert len(first) == 2
    assert len(second) == 2
    assert {row.id for row in first}.isdisjoint({row.id for row in second})


async def test_pending_comments_are_hidden(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="hidden", title_ru="Скрытый")
    service = CommentService(session)
    await service.create(post.id, CommentCreate(body_md="Жду проверки"), author)

    assert await service.tree(post.id) == ([], 0)


async def test_vote_changes_and_cancels(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="voted", title_ru="Голоса")
    service = CommentService(session)
    comment = await service.create(
        post.id,
        CommentCreate(body_md="Оцените"),
        author,
        StubGuard(ALLOWS),
    )

    assert await service.vote(comment.id, author.id, 1) == VoteResult(ups=1, downs=0, my_vote=1)
    # Смена голоса переносит его между счётчиками, а не удваивает.
    assert await service.vote(comment.id, author.id, -1) == VoteResult(ups=0, downs=1, my_vote=-1)
    assert await service.vote(comment.id, author.id, 0) == VoteResult(ups=0, downs=0, my_vote=0)


async def test_downvote_does_not_erase_someone_elses_upvote(
    session: AsyncSession,
    author: User,
) -> None:
    """Минус читателя прибавляется к своему счётчику, а не съедает чужой плюс."""
    post = await make_post(session, author, slug="both-ways", title_ru="Оба голоса")
    service = CommentService(session)
    comment = await service.create(
        post.id,
        CommentCreate(body_md="Спорный тезис"),
        author,
        StubGuard(ALLOWS),
    )
    critic = UserModel(email="critic@example.com", display_name="Критик", slug="critic")
    session.add(critic)
    await session.commit()

    await service.vote(comment.id, author.id, 1)
    result = await service.vote(comment.id, critic.id, -1)

    assert result == VoteResult(ups=1, downs=1, my_vote=-1)


async def test_one_reader_holds_one_vote(session: AsyncSession, author: User) -> None:
    """Повторный тот же голос ничего не удваивает."""
    post = await make_post(session, author, slug="once", title_ru="Один голос")
    service = CommentService(session)
    comment = await service.create(
        post.id,
        CommentCreate(body_md="Оцените"),
        author,
        StubGuard(ALLOWS),
    )

    await service.vote(comment.id, author.id, 1)

    assert await service.vote(comment.id, author.id, 1) == VoteResult(ups=1, downs=0, my_vote=1)


async def test_only_unchecked_comments_reach_the_queue(
    session: AsyncSession,
    author: User,
) -> None:
    """Очередь осталась для одного случая — когда проверить не удалось.

    Всё остальное публикуется или отклоняется само, так что руками разбирают
    только последствия недоступного провайдера.
    """
    post = await make_post(session, author, slug="queued", title_ru="В очереди")
    service = CommentService(session)
    await service.create(
        post.id,
        CommentCreate(body_md="Содержательный комментарий по теме статьи"),
        author,
        StubGuard(ALLOWS),
    )
    await service.create(
        post.id,
        CommentCreate(body_md="Такой же содержательный, но проверить его не вышло"),
        author,
        StubGuard(UNAVAILABLE),
    )

    queue = await service.moderation_queue()

    assert len(queue) == 1
    assert queue[0].ai_verdict == UNCHECKED_NOTE
    assert queue[0].post_title == "В очереди"
    assert queue[0].author_initials == "ЗШ"


async def test_moderation_requires_staff(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="guarded", title_ru="Под охраной")
    reader = UserModel(email="reader@example.com", display_name="Читатель", slug="reader")
    session.add(reader)
    await session.commit()
    comment = await CommentService(session).create(post.id, CommentCreate(body_md="Текст"), author)

    with pytest.raises(PermissionDeniedError):
        await CommentService(session).moderate(comment.id, ModerationStatus.APPROVED, reader)


async def test_comment_endpoint_requires_existing_post(client: AsyncClient, author: User) -> None:
    response = await client.post(
        f"{API}/posts/{uuid4()}/comments",
        headers=as_user(author),
        json={"body_md": "Текст"},
    )

    assert response.status_code == 404


async def test_guest_cannot_comment(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Гостевой формы на сайте нет — и в API двери для гостя тоже нет."""
    post = await make_post(session, author, slug="guest", title_ru="Гость")

    response = await client.post(
        f"{API}/posts/{post.id}/comments",
        json={"body_md": "Текст", "guest_name": "Гость", "captcha_token": "x"},
    )

    assert response.status_code == 401


async def test_comment_list_counts_replies_too(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Под заголовком — все комментарии, а не число веток.

    Ветка из комментария и ответа на него показывала «Комментарии 1»: счётчик
    брал `total`, а тот считает корни — по нему листают страницы.
    """
    post = await make_post(session, author, slug="counted", title_ru="Посчитанный")
    service = CommentService(session)
    root = await service.create(post.id, CommentCreate(body_md="Корень"), author)
    reply = await service.create(post.id, CommentCreate(body_md="Ответ", parent_id=root.id), author)
    for comment in (root, reply):
        await service.moderate(comment.id, ModerationStatus.APPROVED, editor)

    response = await client.get(f"{API}/posts/{post.id}/comments")

    assert response.status_code == 200
    page = response.json()
    assert page["total"] == 1
    assert page["count"] == 2
