"""Telegram: удаление аккаунта и его подтверждение."""

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.comments.schemas import CommentCreate
from app.features.comments.service import CommentService
from app.models import User
from app.shared.enums import UserRole
from tests.conftest import TELEGRAM, as_user, make_post
from tests.moderation_fakes import ALLOWS, StubGuard
from tests.telegram.conftest import CREDENTIALS, ME, PASSWORD, delete_code_for, register_and_confirm


async def test_owner_learns_about_deleted_account(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Читатель уходит сам — владелец узнаёт об этом, а не пересчитывает строки."""
    await register_and_confirm(client)
    TELEGRAM.clear()
    reader = await session.scalar(select(User).where(User.email == CREDENTIALS["email"]))
    assert reader is not None

    response = await client.request(
        "DELETE",
        ME,
        headers=as_user(reader),
        json={"password": PASSWORD, "confirmation": CREDENTIALS["email"]},
    )

    assert response.status_code == 204
    assert await session.scalar(select(func.count()).select_from(User)) == 0
    assert len(TELEGRAM) == 1
    assert "Аккаунт удалён" in TELEGRAM[0]
    assert CREDENTIALS["email"] in TELEGRAM[0]
    assert CREDENTIALS["display_name"] in TELEGRAM[0]
    assert "<b>Язык:</b> русский" in TELEGRAM[0]
    assert str(reader.id) not in TELEGRAM[0]
    # Access-токен живёт ещё четверть часа: без гашения cookie у читателя
    # остался бы ключ от двери, за которой ничего нет.
    assert "shk_access=" in response.headers["set-cookie"]


async def test_deletion_needs_the_password(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Украденная вкладка не должна стирать аккаунт одним нажатием."""
    await register_and_confirm(client)
    reader = await session.scalar(select(User).where(User.email == CREDENTIALS["email"]))
    assert reader is not None

    response = await client.request(
        "DELETE",
        ME,
        headers=as_user(reader),
        json={"password": "не тот пароль", "confirmation": CREDENTIALS["email"]},
    )

    assert response.status_code == 401
    assert await session.scalar(select(func.count()).select_from(User)) == 1


async def test_deletion_needs_the_confirmation_phrase(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Верного пароля мало: удаление подтверждается ещё и своим адресом.

    Пароль читатель вводит в кабинете десятки раз, и одно нажатие не туда не
    должно стирать аккаунт. Фраза подтверждения отделяет осознанное действие
    от случайного и не заменяет ни пароль, ни код.
    """
    await register_and_confirm(client)
    reader = await session.scalar(select(User).where(User.email == CREDENTIALS["email"]))
    assert reader is not None

    response = await client.request(
        "DELETE",
        ME,
        headers=as_user(reader),
        json={"password": PASSWORD, "confirmation": "удалить"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "confirmation_mismatch"
    assert await session.scalar(select(func.count()).select_from(User)) == 1


async def test_account_with_a_password_confirms_deletion_by_code(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Сайт входит только по коду, и пароль, заведённый раньше, не запирает удаление."""
    await register_and_confirm(client)
    reader = await session.scalar(select(User).where(User.email == CREDENTIALS["email"]))
    assert reader is not None
    code = await delete_code_for(client, reader)

    response = await client.request(
        "DELETE",
        ME,
        headers=as_user(reader),
        json={"code": code, "confirmation": CREDENTIALS["email"]},
    )

    assert response.status_code == 204
    assert await session.scalar(select(func.count()).select_from(User)) == 0


async def test_author_with_posts_is_not_deleted(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """У материалов должен остаться автор: такой аккаунт разбирают руками."""
    await make_post(session, author, slug="kept", title_ru="Останется")

    code = await delete_code_for(client, author)

    response = await client.request(
        "DELETE",
        ME,
        headers=as_user(author),
        json={"code": code, "confirmation": author.email},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "account_has_posts"


async def test_reader_comments_outlive_the_account(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Уход одного участника не рвёт чужой разговор: текст остаётся без имени."""
    post = await make_post(session, author, slug="thread", title_ru="Ветка")
    reader = User(
        email="quitter@example.com",
        display_name="Уходящий",
        slug="quitter",
        role=UserRole.READER,
    )
    session.add(reader)
    await session.commit()
    comment = await CommentService(session).create(
        post.id,
        CommentCreate(body_md="Последнее слово."),
        reader,
        StubGuard(ALLOWS),
    )

    code = await delete_code_for(client, reader)

    response = await client.request(
        "DELETE",
        ME,
        headers=as_user(reader),
        json={"code": code, "confirmation": reader.email},
    )

    assert response.status_code == 204
    await session.refresh(comment)
    assert comment.author_id is None
    assert comment.body_md == "Последнее слово."
