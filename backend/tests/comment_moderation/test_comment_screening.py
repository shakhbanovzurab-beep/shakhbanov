"""Модерация комментариев: что именно уходит на проверку и ответ через HTTP."""

from collections.abc import Sequence

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.comments.models import CommentAttachment
from app.features.comments.schemas import CommentCreate
from app.features.comments.service import CommentService
from app.models import User
from app.shared.moderation import ContentGuard, GuardVerdict
from tests.comment_moderation.conftest import LIMIT
from tests.conftest import as_user, make_post
from tests.moderation_fakes import ALLOWS, BLOCKS, StubGuard


async def test_normalized_text_is_what_gets_moderated(
    session: AsyncSession,
    author: User,
) -> None:
    """Проверять надо то же, что сохраняем, иначе фильтр обходится разметкой."""
    post = await make_post(session, author, slug="same", title_ru="Одно и то же")
    guard = StubGuard(ALLOWS)

    comment = await CommentService(session).create(
        post.id,
        CommentCreate(body_md="ПРИ\u200bВЕТ"),
        author,
        guard,
    )

    assert guard.seen_text == comment.body_md == "ПРИВЕТ"


async def test_attachment_of_another_comment_cannot_be_reused(
    session: AsyncSession,
    author: User,
) -> None:
    """Чужую картинку нельзя переставить в свой комментарий.

    Иначе изображение, одобренное в одном обсуждении, всплывало бы в другом,
    да ещё и исчезало бы из исходного комментария.
    """
    post = await make_post(session, author, slug="steal", title_ru="Чужое")
    service = CommentService(session)
    owner = await service.create(
        post.id,
        CommentCreate(body_md="мой комментарий с картинкой"),
        author,
        StubGuard(ALLOWS),
    )
    picture = CommentAttachment(
        comment_id=owner.id,
        file_name="a.png",
        file_size=10,
        content_type="image/png",
        storage_key="uploads/2026/09/a.png",
    )
    session.add(picture)
    await session.commit()

    thief = await service.create(
        post.id,
        CommentCreate(body_md="а вот и я", attachment_ids=[picture.id]),
        author,
        StubGuard(ALLOWS),
    )

    await session.refresh(picture)
    assert picture.comment_id == owner.id
    assert thief.attachments == []


# --- Через HTTP ------------------------------------------------------------


async def test_endpoint_answers_with_the_reason(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Читателю приходит понятная причина, а не голая ошибка отправки."""
    post = await make_post(session, author, slug="api", title_ru="Через API")

    async def _blocks(self: ContentGuard, text: str, images: Sequence[str] = ()) -> GuardVerdict:
        del self, text, images
        return BLOCKS

    monkeypatch.setattr(ContentGuard, "inspect", _blocks)

    response = await client.post(
        f"/api/v1/posts/{post.id}/comments",
        headers=as_user(author),
        json={"body_md": "текст с руганью"},
    )

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "content_rejected"
    assert "нецензурная лексика" in body["error"]["message"]


async def test_endpoint_refuses_oversized_body_before_anything_else(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Мегабайт текста отсекается схемой, до нормализации и до модели."""
    post = await make_post(session, author, slug="huge", title_ru="Огромно")

    response = await client.post(
        f"/api/v1/posts/{post.id}/comments",
        headers=as_user(author),
        json={"body_md": "я" * (LIMIT * 100)},
    )

    assert response.status_code == 422
