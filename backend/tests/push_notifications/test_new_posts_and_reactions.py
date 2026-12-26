"""Новые источники событий: вышедшая статья и реакция на материал."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.notifications.models import Notification
from app.features.notifications.push import dispatch
from app.features.notifications.push.crypto import VapidKeys
from app.features.notifications.push.schemas import SubscriptionIn
from app.features.notifications.push.service import PushService as Subscriptions
from app.features.notifications.service import NotificationService
from app.features.reactions.service import ReactionService
from app.models import Category, User
from app.shared.enums import Locale, NotificationKind
from tests.conftest import make_post
from tests.push_notifications.conftest import Browser, PushService


async def _count(session: AsyncSession, kind: NotificationKind) -> int:
    return (
        await session.scalar(
            select(func.count()).select_from(Notification).where(Notification.kind == kind),
        )
        or 0
    )


async def test_new_post_rings_every_reader_once(
    session: AsyncSession,
    author: User,
    reader: User,
    stranger: User,
) -> None:
    """Статья звонит каждому читателю, кроме автора, — и только один раз."""
    assert stranger.settings is not None
    stranger.settings.post_notifications = False
    await session.commit()
    post = await make_post(session, author, slug="fresh", title_ru="Свежая статья")
    service = NotificationService(session)

    first = await service.broadcast_new_post(post)
    again = await service.broadcast_new_post(post)

    assert (first, again) == (1, 0)
    assert await service.unread_count(reader.id) == 1
    assert await service.unread_count(author.id) == 0
    assert await service.unread_count(stranger.id) == 0
    page = await service.feed(reader.id, Locale.RU)
    assert page.items[0].kind == NotificationKind.NEW_POST
    assert page.items[0].url == "/blog/fresh"
    assert page.items[0].actor is not None
    assert page.items[0].actor.display_name == author.display_name


async def test_old_posts_and_news_do_not_ring(
    session: AsyncSession,
    author: User,
    reader: User,
) -> None:
    """Правка старой статьи и выпуск новости никого не будят."""
    del reader
    old = await make_post(
        session,
        author,
        slug="old",
        title_ru="Старая",
        published_at=datetime.now(UTC) - timedelta(days=30),
    )
    news = Category(slug="news", name_ru="Новости", name_en="News")
    session.add(news)
    await session.commit()
    flash = await make_post(session, author, slug="flash", title_ru="Новость", category=news)
    service = NotificationService(session)

    assert await service.broadcast_new_post(old) == 0
    assert await service.broadcast_new_post(flash) == 0
    assert await _count(session, NotificationKind.NEW_POST) == 0


async def test_new_post_is_pushed_to_subscribed_readers(
    session: AsyncSession,
    author: User,
    reader: User,
    vapid: VapidKeys,
    push_service: PushService,
) -> None:
    """Рассылка ставит push в ту же очередь, и браузер видит название статьи."""
    del vapid
    browser = Browser.new()
    await Subscriptions(session).subscribe(
        reader,
        SubscriptionIn.model_validate(browser.subscription()),
        None,
    )
    post = await make_post(session, author, slug="fresh", title_ru="Свежая статья")

    await NotificationService(session).broadcast_new_post(post)
    await dispatch.drain(session)

    message = browser.decrypt(push_service.requests[0].content)
    assert message == {**message, "title": "Новая статья", "body": "Свежая статья"}
    assert message["url"] == "/blog/fresh"


async def test_reaction_tells_the_author_once_per_reader(
    session: AsyncSession,
    author: User,
    reader: User,
    stranger: User,
) -> None:
    """Реакция звонит автору один раз на читателя; свёртка — по материалу."""
    post = await make_post(session, author, slug="liked", title_ru="Понравилась")
    reactions = ReactionService(session)

    await reactions.toggle(reader.id, post.id, "🔥")
    await reactions.toggle(reader.id, post.id, "❤️")
    await reactions.toggle(reader.id, post.id, "🔥")
    await reactions.toggle(reader.id, post.id, "🔥")
    await reactions.toggle(stranger.id, post.id, "👏")
    await reactions.toggle(author.id, post.id, "🤔")

    assert await _count(session, NotificationKind.POST_REACTION) == 2
    page = await NotificationService(session).feed(author.id, Locale.RU)
    assert len(page.items) == 1
    assert page.items[0].group_count == 2
    assert page.items[0].url == "/blog/liked"


async def test_reaction_respects_the_bell_switch(
    session: AsyncSession,
    author: User,
    reader: User,
) -> None:
    """Выключенные уведомления об ответах выключают и реакции."""
    assert author.settings is not None
    author.settings.reply_notifications = False
    await session.commit()
    post = await make_post(session, author, slug="quiet", title_ru="Тихая")

    await ReactionService(session).toggle(reader.id, post.id, "🔥")

    assert await _count(session, NotificationKind.POST_REACTION) == 0
