"""Кабинет: уведомления обсуждения и их лента."""

import json

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.comments.schemas import CommentCreate
from app.features.comments.service import CommentService
from app.features.notifications.realtime import channel_of
from app.features.notifications.service import NotificationService
from app.models import User
from app.shared.enums import Locale, ModerationStatus, NotificationKind
from tests.conftest import make_post
from tests.moderation_fakes import ALLOWS, StubGuard


async def test_reply_notifies_the_author_once(
    session: AsyncSession,
    author: User,
    editor: User,
    reader: User,
) -> None:
    """Ответ на реплику извещает её автора — и извещает один раз."""
    post = await make_post(session, author, slug="talk", title_ru="Разговор")
    service = CommentService(session)
    parent = await service.create(
        post.id,
        CommentCreate(body_md="Первая реплика в ветке обсуждения."),
        author,
        StubGuard(ALLOWS),
    )
    reply = await service.create(
        post.id,
        CommentCreate(body_md="Ответ на неё, тоже содержательный.", parent_id=parent.id),
        reader,
        StubGuard(ALLOWS),
    )

    # Повторное одобрение той же реплики не должно звонить второй раз.
    await service.moderate(reply.id, ModerationStatus.APPROVED, editor)

    notifications = NotificationService(session)
    assert await notifications.unread_count(author.id) == 1
    page = await notifications.feed(author.id, Locale.RU)
    assert page.items[0].kind == NotificationKind.COMMENT_REPLY
    assert page.items[0].actor is not None
    assert page.items[0].actor.display_name == "Читатель"
    assert page.items[0].url == f"/blog/talk#comment-{reply.id}"


async def test_reply_notification_respects_the_setting(
    session: AsyncSession,
    author: User,
    reader: User,
) -> None:
    """Выключенный тумблер выключает уведомление, а не украшает настройки."""
    assert author.settings is not None
    author.settings.reply_notifications = False
    author.settings.reply_emails = False
    await session.commit()

    post = await make_post(session, author, slug="quiet", title_ru="Тишина")
    service = CommentService(session)
    parent = await service.create(
        post.id,
        CommentCreate(body_md="Реплика автора материала."),
        author,
        StubGuard(ALLOWS),
    )
    await service.create(
        post.id,
        CommentCreate(
            body_md="Ответ, о котором автор просил не сообщать.",
            parent_id=parent.id,
        ),
        reader,
        StubGuard(ALLOWS),
    )

    assert await NotificationService(session).unread_count(author.id) == 0


async def test_vote_notifies_once_per_voter(
    session: AsyncSession,
    author: User,
    reader: User,
) -> None:
    """Снятый и поставленный заново голос не звонит второй раз."""
    post = await make_post(session, author, slug="voted", title_ru="С голосом")
    service = CommentService(session)
    comment = await service.create(
        post.id,
        CommentCreate(body_md="Реплика, за которую голосуют."),
        author,
        StubGuard(ALLOWS),
    )

    await service.vote(comment.id, reader.id, 1)
    await service.vote(comment.id, reader.id, 0)
    await service.vote(comment.id, reader.id, 1)

    assert await NotificationService(session).unread_count(author.id) == 1


async def test_own_reply_notifies_nobody(session: AsyncSession, author: User) -> None:
    """Ответ самому себе не событие."""
    post = await make_post(session, author, slug="solo", title_ru="Сам с собой")
    service = CommentService(session)
    parent = await service.create(
        post.id,
        CommentCreate(body_md="Первая мысль по материалу."),
        author,
        StubGuard(ALLOWS),
    )
    await service.create(
        post.id,
        CommentCreate(
            body_md="И дополнение к ней от того же автора.",
            parent_id=parent.id,
        ),
        author,
        StubGuard(ALLOWS),
    )

    assert await NotificationService(session).unread_count(author.id) == 0


async def test_a_group_is_never_split_between_pages(
    session: AsyncSession,
    author: User,
    reader: User,
) -> None:
    """Свёрнутое событие не показывается дважды с разными счётчиками.

    Двое, оценивших одну реплику, — это одна строка. Разорванная границей
    страницы, она показалась бы двумя одинаковыми строками, и читатель решил
    бы, что оценивали дважды. Поэтому группа, которая не помещается в остаток
    страницы, целиком уезжает на следующую.
    """
    post = await make_post(session, author, slug="grouped", title_ru="Свёрнутое")
    comment = await CommentService(session).create(
        post.id,
        CommentCreate(body_md="Реплика, которую оценили двое."),
        author,
        StubGuard(ALLOWS),
    )
    service = NotificationService(session)
    # Порядок создания — от старых к новым: два голоса, затем два события
    # аккаунта. В ленте они лягут в обратном порядке.
    for index in range(2):
        await service.notify(
            author.id,
            NotificationKind.COMMENT_LIKE,
            actor_id=reader.id,
            post_id=post.id,
            comment_id=comment.id,
            dedupe_key=f"like:{index}",
        )
    for index in range(2):
        await service.notify(author.id, NotificationKind.ACCOUNT, dedupe_key=f"account:{index}")

    first = await service.feed(author.id, Locale.RU, limit=2)
    second = await service.feed(author.id, Locale.RU, limit=2, cursor=first.next_cursor)

    # На первой странице — только события аккаунта: голос, который иначе
    # оторвался бы от своей пары, отложен целиком.
    assert [item.kind for item in first.items] == [
        NotificationKind.ACCOUNT,
        NotificationKind.ACCOUNT,
    ]
    assert [item.group_count for item in second.items] == [2]
    assert second.next_cursor is None


async def test_a_group_longer_than_the_page_still_advances(
    session: AsyncSession,
    author: User,
    reader: User,
) -> None:
    """Группа шире страницы делится — иначе лента не сдвинется никогда."""
    post = await make_post(session, author, slug="many-likes", title_ru="Много голосов")
    comment = await CommentService(session).create(
        post.id,
        CommentCreate(body_md="Реплика, которую оценили очень многие."),
        author,
        StubGuard(ALLOWS),
    )
    service = NotificationService(session)
    for index in range(5):
        await service.notify(
            author.id,
            NotificationKind.COMMENT_LIKE,
            actor_id=reader.id,
            post_id=post.id,
            comment_id=comment.id,
            dedupe_key=f"like:{index}",
        )

    first = await service.feed(author.id, Locale.RU, limit=2)
    second = await service.feed(author.id, Locale.RU, limit=2, cursor=first.next_cursor)

    assert first.items and first.next_cursor is not None
    assert second.items
    # Строки не повторяются: границы страниц не пересекаются.
    assert not set(first.items[0].group_ids) & set(second.items[0].group_ids)


async def test_unread_count_reaches_open_tabs(
    session: AsyncSession,
    reader: User,
    redis_client: Redis,
) -> None:
    """Счётчик уезжает в канал вкладок вместе с записью уведомления.

    Опрос раз в минуту показывал ответ на комментарий в среднем через
    полминуты после того, как он пришёл. Здесь проверяется, что число
    действительно публикуется, а не что «где-то есть код рассылки».
    """
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(channel_of(reader.id))
    # Первое сообщение подписки — подтверждение самой подписки.
    await pubsub.get_message(timeout=2)

    await NotificationService(session).notify(
        reader.id,
        NotificationKind.ACCOUNT,
        dedupe_key="live",
    )

    message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=5)
    await pubsub.aclose()

    assert message is not None
    assert json.loads(message["data"]) == {"unread": 1}
