"""Telegram: события сайта и попытки злоупотребления доходят до владельца."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import telegram
from app.core.config import settings
from app.features.comments.schemas import CommentCreate
from app.features.comments.service import CommentService
from app.models import User
from tests.conftest import TELEGRAM, make_post
from tests.moderation_fakes import ALLOWS, BLOCKS, StubGuard
from tests.telegram.conftest import AUTH, CREDENTIALS, register_and_confirm


async def test_registration_reaches_the_owner(client: AsyncClient) -> None:
    """О новом читателе владелец узнаёт, когда почта подтверждена: кто он и на каком языке."""
    await register_and_confirm(client)

    assert len(TELEGRAM) == 1
    assert "Новый пользователь" in TELEGRAM[0]
    assert CREDENTIALS["display_name"] in TELEGRAM[0]
    assert CREDENTIALS["email"] in TELEGRAM[0]
    assert "<b>Язык:</b> русский" in TELEGRAM[0]
    assert "ID" not in TELEGRAM[0]
    assert "#регистрация" in TELEGRAM[0]


async def test_unconfirmed_registration_says_nothing(client: AsyncClient) -> None:
    """Заполненная форма — ещё не аккаунт, и звать владельца незачем."""
    await client.post(f"{AUTH}/register", json=CREDENTIALS)

    assert TELEGRAM == []


async def test_comment_reaches_the_owner(session: AsyncSession, author: User) -> None:
    """Комментарий виден владельцу сразу: кто написал и под каким материалом."""
    post = await make_post(session, author, slug="gradient", title_ru="Градиент")

    await CommentService(session).create(
        post.id,
        CommentCreate(body_md="Спасибо за разбор."),
        author,
        StubGuard(ALLOWS),
    )

    assert len(TELEGRAM) == 1
    assert "Новый комментарий" in TELEGRAM[0]
    assert f"{settings.site_url}/blog/gradient" in TELEGRAM[0]
    assert "Спасибо за разбор." not in TELEGRAM[0]
    assert author.display_name in TELEGRAM[0]
    assert author.email in TELEGRAM[0]
    assert "<b>Язык:</b> русский" in TELEGRAM[0]
    assert str(author.id) not in TELEGRAM[0]


async def test_feedback_reaches_the_owner(client: AsyncClient) -> None:
    """Вопрос с формы приходит и письмом, и в телефон — с тем, кто спросил."""
    response = await client.post(
        "/api/v1/feedback/questions",
        json={
            "name": "Читатель",
            "email": "reader@example.com",
            "body": "Когда будет разбор трансформеров?",
            "accepted_privacy": True,
        },
    )

    assert response.status_code == 202
    question = next(message for message in TELEGRAM if "#вопрос" in message)
    assert "reader@example.com" in question
    assert "Читатель" in question
    assert "трансформеров" not in question


# --- Злоупотребление ---


async def test_abuse_is_reported_once_per_window() -> None:
    """Сообщение уходит на пороге серии, а не на каждом отказе.

    Иначе первый же сканер портов зальёт канал сотней сообщений в минуту, и
    именно в этот момент важное сообщение утонет.
    """
    threshold = settings.telegram_abuse_threshold

    for _ in range(threshold * 3):
        await telegram.report_abuse("rate_limit", identity="ip:203.0.113.7", detail="Путь: /")

    assert len(TELEGRAM) == 1
    assert "203.0.113.7" not in TELEGRAM[0]
    assert telegram.fingerprint("ip:203.0.113.7") in TELEGRAM[0]
    assert "#абьюз" in TELEGRAM[0]


async def test_different_sources_are_counted_apart() -> None:
    """Серия считается по источнику: чужие отказы не приближают порог соседа."""
    for index in range(settings.telegram_abuse_threshold):
        await telegram.report_abuse("rate_limit", identity=f"ip:198.51.100.{index}", detail="")

    assert TELEGRAM == []


async def test_rejected_comment_counts_as_abuse(
    session: AsyncSession,
    author: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Поток спама виден владельцу — но одним сообщением, а не потоком."""
    monkeypatch.setattr(settings, "telegram_abuse_threshold", 2)
    post = await make_post(session, author, slug="spam", title_ru="Спам")
    service = CommentService(session)

    for _ in range(2):
        with pytest.raises(Exception, match="не опубликован"):
            await service.create(
                post.id,
                CommentCreate(body_md="Купите ставки на спорт, переходите по ссылке."),
                author,
                StubGuard(BLOCKS),
            )

    assert len(TELEGRAM) == 1
    assert "#абьюз" in TELEGRAM[0]
