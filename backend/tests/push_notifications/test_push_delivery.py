"""Звонарь: от события до сообщения, которое расшифровывает браузер."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.comments.schemas import CommentCreate
from app.features.comments.service import CommentService
from app.features.notifications.models import Notification
from app.features.notifications.push import dispatch
from app.features.notifications.push.crypto import VapidKeys
from app.features.notifications.push.models import PushDelivery, PushSubscription
from app.features.notifications.push.schemas import SubscriptionIn
from app.features.notifications.push.service import PushService as Subscriptions
from app.features.notifications.service import NotificationService
from app.models import Comment, User
from app.shared.enums import NotificationKind, PushStatus
from tests.conftest import make_post
from tests.moderation_fakes import ALLOWS, StubGuard
from tests.push_notifications.conftest import Browser, PushService


async def _subscribe(session: AsyncSession, user: User) -> Browser:
    browser = Browser.new()
    incoming = SubscriptionIn.model_validate(browser.subscription())
    await Subscriptions(session).subscribe(user, incoming, "Mozilla/5.0 Firefox/131.0")
    return browser


async def _reply(session: AsyncSession, author: User, reader: User) -> Comment:
    """Читатель отвечает на реплику автора под статьёй «Разговор»."""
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
    return await session.get_one(Comment, reply.id)


async def _deliveries(session: AsyncSession) -> list[PushDelivery]:
    rows = await session.scalars(
        select(PushDelivery).execution_options(populate_existing=True),
    )
    return list(rows.all())


async def test_reply_reaches_the_browser_once(
    session: AsyncSession,
    author: User,
    reader: User,
    vapid: VapidKeys,
    push_service: PushService,
    kicks: list[datetime],
) -> None:
    """Ответ на реплику доходит до браузера автора один раз и читается им."""
    del vapid
    browser = await _subscribe(session, author)
    reply = await _reply(session, author, reader)
    assert kicks, "событие будит воркер доставки"

    report = await dispatch.drain(session)
    again = await dispatch.drain(session)

    assert (report.sent, again.sent) == (1, 0)
    assert len(push_service.requests) == 1
    request = push_service.requests[0]
    assert request.headers["Content-Encoding"] == "aes128gcm"
    assert request.headers["Authorization"].startswith("vapid t=")
    assert request.headers["Urgency"] == "normal"
    assert int(request.headers["TTL"]) > 0

    message = browser.decrypt(request.content)
    notification = await session.scalar(select(Notification))
    assert notification is not None
    assert message["title"] == "Читатель ответил на ваш комментарий"
    assert message["body"] == "Ответ на неё, тоже содержательный."
    assert message["url"] == f"/blog/talk#comment-{reply.id}"
    assert message["id"] == str(notification.id)
    assert author.email not in str(message)
    [delivery] = await _deliveries(session)
    assert delivery.status == PushStatus.SENT


async def test_disabled_category_queues_nothing_but_keeps_the_bell(
    session: AsyncSession,
    author: User,
    reader: User,
    vapid: VapidKeys,
    push_service: PushService,
) -> None:
    """Выключенная категория выключает push, а колокольчик остаётся."""
    del vapid
    assert author.settings is not None
    author.settings.push_replies = False
    await session.commit()
    await _subscribe(session, author)
    await _reply(session, author, reader)

    await dispatch.drain(session)

    assert push_service.requests == []
    assert await _deliveries(session) == []
    assert await NotificationService(session).unread_count(author.id) == 1


async def test_read_on_site_before_delivery_is_not_pushed(
    session: AsyncSession,
    author: User,
    reader: User,
    vapid: VapidKeys,
    push_service: PushService,
) -> None:
    """Прочитанное на сайте раньше, чем дошла очередь, не звонит."""
    del vapid
    await _subscribe(session, author)
    await _reply(session, author, reader)
    await NotificationService(session).mark_all_read(author.id)

    report = await dispatch.drain(session)

    assert report.skipped == 1
    assert push_service.requests == []
    [delivery] = await _deliveries(session)
    assert (delivery.status, delivery.last_error) == (PushStatus.SKIPPED, "read")


async def test_gone_subscription_is_removed(
    session: AsyncSession,
    author: User,
    vapid: VapidKeys,
    push_service: PushService,
) -> None:
    """410 от службы: подписки больше нет, и устройство удаляется."""
    del vapid
    push_service.status = 410
    await _subscribe(session, author)
    await NotificationService(session).notify(author.id, NotificationKind.ACCOUNT)

    report = await dispatch.drain(session)

    assert report.devices_removed == 1
    assert await session.scalar(select(func.count()).select_from(PushSubscription)) == 0


async def test_busy_service_is_retried_then_given_up(
    session: AsyncSession,
    author: User,
    vapid: VapidKeys,
    push_service: PushService,
) -> None:
    """503 — повтор позже с паузой; после пяти попыток — отказ без шума."""
    del vapid
    push_service.status = 503
    push_service.headers = {"Retry-After": "120"}
    await _subscribe(session, author)
    await NotificationService(session).notify(author.id, NotificationKind.ACCOUNT)

    first = await dispatch.drain(session)
    [delivery] = await _deliveries(session)
    assert first.retried == 1
    assert delivery.status == PushStatus.PENDING
    assert delivery.next_attempt_at >= datetime.now(UTC) + timedelta(seconds=110)
    assert (await dispatch.drain(session)).retried == 0, "пауза ещё не прошла"

    for _ in range(dispatch.MAX_ATTEMPTS):
        await session.execute(
            update(PushDelivery).values(next_attempt_at=datetime.now(UTC) - timedelta(hours=2)),
        )
        await session.commit()
        await dispatch.drain(session)

    [delivery] = await _deliveries(session)
    assert delivery.status == PushStatus.FAILED
    assert delivery.attempts == dispatch.MAX_ATTEMPTS
    assert len(push_service.requests) == dispatch.MAX_ATTEMPTS


async def test_revoked_sessions_silence_old_devices(
    session: AsyncSession,
    author: User,
    vapid: VapidKeys,
    push_service: PushService,
) -> None:
    """«Завершить все сеансы» отключает и устройства, подписанные до этого."""
    del vapid
    await _subscribe(session, author)
    await NotificationService(session).notify(author.id, NotificationKind.ACCOUNT)
    author.token_version += 1
    await session.commit()

    report = await dispatch.drain(session)

    assert report.devices_removed == 1
    assert push_service.requests == []


async def test_device_hourly_cap_stops_the_flood(
    session: AsyncSession,
    author: User,
    vapid: VapidKeys,
    push_service: PushService,
) -> None:
    """Шквал событий: сверх часового предела устройство не звенит."""
    del vapid
    await _subscribe(session, author)
    service = NotificationService(session)
    for _ in range(dispatch.HOURLY_CAP + 3):
        await service.notify(author.id, NotificationKind.ACCOUNT)

    report = await dispatch.drain(session)

    assert report.sent == dispatch.HOURLY_CAP
    assert report.skipped == 3
    assert await service.unread_count(author.id) == dispatch.HOURLY_CAP + 3


async def test_account_event_shows_no_details_on_lock_screen(
    session: AsyncSession,
    author: User,
    vapid: VapidKeys,
    push_service: PushService,
) -> None:
    """Событие безопасности: на экране блокировки только факт, без подробностей."""
    del vapid
    browser = await _subscribe(session, author)
    await NotificationService(session).notify(
        author.id,
        NotificationKind.ACCOUNT,
        payload={"excerpt": "Почта сменена на new@example.org"},
    )

    await dispatch.drain(session)

    message = browser.decrypt(push_service.requests[0].content)
    assert message["title"] == "Изменение в аккаунте"
    assert "example.org" not in message["body"]
    assert message["url"] == "/account?tab=security"


async def test_votes_collapse_on_device_and_at_the_service(
    session: AsyncSession,
    author: User,
    reader: User,
    vapid: VapidKeys,
    push_service: PushService,
) -> None:
    """Голос за реплику: одна метка на экране и одна тема у службы доставки."""
    del vapid
    browser = await _subscribe(session, author)
    reply = await _reply(session, reader, author)
    await CommentService(session).vote(reply.id, reader.id, 1)

    await dispatch.drain(session)

    [request] = push_service.requests
    assert request.headers["Urgency"] == "low"
    assert request.headers["Topic"] == f"like-{reply.id.hex[:24]}"
    assert browser.decrypt(request.content)["title"] == "Вашу реплику оценили"


async def test_moderator_decision_stays_in_the_bell(
    session: AsyncSession,
    author: User,
    vapid: VapidKeys,
    push_service: PushService,
) -> None:
    """Решение модератора видно в колокольчике, но на устройство не уходит."""
    del vapid
    await _subscribe(session, author)
    await NotificationService(session).notify(
        author.id,
        NotificationKind.COMMENT_STATUS,
        payload={"status": "approved"},
    )

    await dispatch.drain(session)

    assert push_service.requests == []
    assert await _deliveries(session) == []
    assert await NotificationService(session).unread_count(author.id) == 1
