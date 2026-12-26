"""Кабинет: изоляция данных читателя и его собственные реплики."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.comments.schemas import CommentCreate
from app.features.comments.service import CommentService
from app.features.favorites.service import FavoriteService
from app.features.notes.schemas import NoteCreate
from app.features.notes.service import NoteService
from app.features.notifications.service import NotificationService
from app.models import User
from app.shared.enums import Locale, NotificationKind
from tests.cabinet.conftest import API
from tests.conftest import as_user, make_post


async def test_notes_of_another_reader_are_invisible(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
    reader: User,
    stranger: User,
) -> None:
    """Подмена идентификатора не открывает чужие заметки."""
    post = await make_post(session, author, slug="isolated", title_ru="Изоляция")
    theirs, _ = await NoteService(session).create(
        stranger.id,
        NoteCreate(post_id=post.id, text="Чужой фрагмент"),
    )

    listed = await client.get(f"{API}/notes/", headers=as_user(reader))
    removed = await client.delete(f"{API}/notes/{theirs.id}", headers=as_user(reader))

    assert listed.json()["items"] == []
    assert removed.status_code == 403
    assert await NoteService(session).count_for_user(stranger.id) == 1


async def test_notifications_of_another_reader_are_invisible(
    client: AsyncClient,
    session: AsyncSession,
    reader: User,
    stranger: User,
) -> None:
    """Чужое уведомление не читается и не удаляется по идентификатору."""
    service = NotificationService(session)
    await service.notify(stranger.id, NotificationKind.ACCOUNT, dedupe_key="theirs")
    theirs = await service.feed(stranger.id, Locale.RU)

    listed = await client.get(f"{API}/notifications/", headers=as_user(reader))
    await client.post(
        f"{API}/notifications/remove",
        headers=as_user(reader),
        json={"ids": [str(item.id) for item in theirs.items]},
    )

    assert listed.json()["items"] == []
    assert await service.unread_count(stranger.id) == 1


async def test_favorites_of_another_reader_are_invisible(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
    reader: User,
    stranger: User,
) -> None:
    """Массовое снятие с чужими идентификаторами не трогает чужое."""
    post = await make_post(session, author, slug="theirs", title_ru="Чужое")
    service = FavoriteService(session)
    await service.add(stranger.id, post.id)

    listed = await client.get(f"{API}/favorites/", headers=as_user(reader))
    await client.post(
        f"{API}/favorites/remove",
        headers=as_user(reader),
        json={"ids": [str(post.id)]},
    )

    assert listed.json()["items"] == []
    assert await service.count(stranger.id) == 1


async def test_saving_the_same_post_twice_is_idempotent(
    session: AsyncSession,
    author: User,
    reader: User,
) -> None:
    """Два нажатия на сердечко подряд не заводят две записи."""
    post = await make_post(session, author, slug="hearted", title_ru="С сердечком")
    service = FavoriteService(session)

    first = await service.add(reader.id, post.id)
    second = await service.add(reader.id, post.id)

    assert first is True
    assert second is False
    assert await service.count(reader.id) == 1


async def test_unpublished_favorite_stays_visible(
    session: AsyncSession,
    author: User,
    reader: User,
) -> None:
    """Материал сняли с публикации — запись остаётся, и её можно убрать.

    Прежде такая запись исчезала из списка, но оставалась в счётчике:
    читатель видел «два материала» и одну карточку.
    """
    from app.shared.enums import PostStatus  # noqa: PLC0415

    post = await make_post(session, author, slug="pulled", title_ru="Снятый")
    service = FavoriteService(session)
    await service.add(reader.id, post.id)
    post.status = PostStatus.ARCHIVED
    await session.commit()

    page = await service.list_items(reader.id, Locale.RU)

    assert len(page.items) == 1
    assert page.items[0].post is None
    assert await service.remove(reader.id, post.id) is True


async def test_my_comments_show_the_ones_awaiting_moderation(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
    reader: User,
) -> None:
    """Кабинет показывает и непроверенные реплики.

    Молчать о ждущей модерации значит делать вид, что текста не было: со
    стороны это неотличимо от потери данных сайтом.
    """
    post = await make_post(session, author, slug="mine-comments", title_ru="Мои реплики")
    await CommentService(session).create(
        post.id,
        CommentCreate(body_md="Реплика, которую ещё не проверили."),
        reader,
    )

    response = await client.get(f"{API}/me/comments", headers=as_user(reader))

    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["status"] == "pending"
    assert items[0]["post_title"] == "Мои реплики"
    assert items[0]["post_available"] is True
