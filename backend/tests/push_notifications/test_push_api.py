"""Звонарь: подписка устройства, отписка, смена подписки и права."""

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.notifications.push.crypto import VapidKeys
from app.features.notifications.push.devices import endpoint_hash
from app.features.notifications.push.models import PushSubscription
from app.models import User
from tests.conftest import as_user
from tests.push_notifications.conftest import API, Browser, PushService

CHROME = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36"


async def _count(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(PushSubscription)) or 0


async def test_state_says_push_is_off_without_vapid(client: AsyncClient, reader: User) -> None:
    """Сервер без ключей честно говорит, что push не настроен, и не подписывает."""
    state = await client.post(f"{API}/state", json={}, headers=as_user(reader))
    assert state.status_code == 200
    assert state.json()["enabled"] is False
    assert state.json()["public_key"] is None

    refused = await client.post(
        f"{API}/subscriptions",
        json=Browser.new().subscription(),
        headers=as_user(reader),
    )
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "push_disabled"


async def test_push_requires_sign_in(client: AsyncClient, vapid: VapidKeys) -> None:
    """Подписать браузер и узнать список устройств может только вошедший."""
    del vapid
    assert (await client.post(f"{API}/state", json={})).status_code == 401
    browser = Browser.new()
    assert (
        await client.post(f"{API}/subscriptions", json=browser.subscription())
    ).status_code == 401


async def test_subscribe_stores_sealed_device_once(
    client: AsyncClient,
    session: AsyncSession,
    reader: User,
    vapid: VapidKeys,
) -> None:
    """Подписка сохраняется запечатанной, а повтор того же браузера её не множит."""
    browser = Browser.new()
    headers = {**as_user(reader), "User-Agent": CHROME}

    first = await client.post(f"{API}/subscriptions", json=browser.subscription(), headers=headers)
    again = await client.post(f"{API}/subscriptions", json=browser.subscription(), headers=headers)

    assert first.status_code == again.status_code == 200
    body = again.json()
    assert body["enabled"] is True
    assert body["public_key"] == vapid.public
    assert body["this_device"] is True
    assert [device["device_label"] for device in body["devices"]] == ["Chrome · Android"]
    assert "endpoint" not in body["devices"][0]
    assert await _count(session) == 1

    row = await session.scalar(select(PushSubscription))
    assert row is not None
    assert row.endpoint_hash == endpoint_hash(browser.endpoint)
    assert browser.endpoint not in row.sealed
    assert browser.p256dh not in row.sealed


async def test_unknown_service_and_broken_keys_are_rejected(
    client: AsyncClient,
    reader: User,
    vapid: VapidKeys,
) -> None:
    """Адрес не у службы доставки и испорченный ключ не принимаются."""
    del vapid
    internal = Browser.new(host="redis.internal")
    response = await client.post(
        f"{API}/subscriptions",
        json=internal.subscription(),
        headers=as_user(reader),
    )
    assert response.status_code == 422

    broken = Browser.new().subscription()
    broken["keys"]["p256dh"] = "AAAA"
    response = await client.post(f"{API}/subscriptions", json=broken, headers=as_user(reader))
    assert response.status_code == 422


async def test_same_browser_moves_to_the_account_that_signed_in(
    client: AsyncClient,
    session: AsyncSession,
    reader: User,
    stranger: User,
    vapid: VapidKeys,
) -> None:
    """Общий компьютер: после входа другого читателя прежнему ничего не приходит."""
    del vapid
    browser = Browser.new()
    await client.post(f"{API}/subscriptions", json=browser.subscription(), headers=as_user(reader))
    await client.post(
        f"{API}/subscriptions",
        json=browser.subscription(),
        headers=as_user(stranger),
    )

    reader_state = await client.post(f"{API}/state", json={}, headers=as_user(reader))
    assert reader_state.json()["devices"] == []
    owner = await session.scalar(select(PushSubscription.user_id))
    assert owner == stranger.id


async def test_unsubscribe_and_remove_touch_only_own_devices(
    client: AsyncClient,
    session: AsyncSession,
    reader: User,
    stranger: User,
    vapid: VapidKeys,
) -> None:
    """Отписка своего браузера, удаление по номеру и «все устройства» — только свои."""
    del vapid
    mine, other, theirs = Browser.new(), Browser.new(), Browser.new()
    for browser in (mine, other):
        await client.post(
            f"{API}/subscriptions",
            json=browser.subscription(),
            headers=as_user(reader),
        )
    foreign = await client.post(
        f"{API}/subscriptions",
        json=theirs.subscription(),
        headers=as_user(stranger),
    )
    foreign_id = foreign.json()["devices"][0]["id"]

    gone = await client.post(
        f"{API}/unsubscribe",
        json={"endpoint": mine.endpoint},
        headers=as_user(reader),
    )
    assert len(gone.json()["devices"]) == 1

    attempt = await client.delete(f"{API}/subscriptions/{foreign_id}", headers=as_user(reader))
    assert attempt.status_code == 200
    assert await _count(session) == 2

    everything = await client.delete(f"{API}/subscriptions", headers=as_user(reader))
    assert everything.json()["devices"] == []
    assert await _count(session) == 1


async def test_service_worker_renews_subscription_by_old_endpoint(
    client: AsyncClient,
    session: AsyncSession,
    reader: User,
    vapid: VapidKeys,
) -> None:
    """Смена подписки идёт без сессии, но только по знанию прежнего адреса."""
    del vapid
    old, new = Browser.new(), Browser.new()
    await client.post(f"{API}/subscriptions", json=old.subscription(), headers=as_user(reader))

    unknown = await client.post(
        f"{API}/renew",
        json={"old_endpoint": Browser.new().endpoint, "subscription": new.subscription()},
    )
    assert unknown.status_code == 404

    renewed = await client.post(
        f"{API}/renew",
        json={"old_endpoint": old.endpoint, "subscription": new.subscription()},
    )
    assert renewed.status_code == 204
    row = await session.scalar(select(PushSubscription))
    assert row is not None
    await session.refresh(row)
    assert row.endpoint_hash == endpoint_hash(new.endpoint)
    assert row.user_id == reader.id


async def test_probe_reaches_this_browser_and_is_throttled(
    client: AsyncClient,
    reader: User,
    vapid: VapidKeys,
    push_service: PushService,
) -> None:
    """Проверочное сообщение уходит сразу, читается браузером и не чаще раза в 30 с."""
    del vapid
    browser = Browser.new()
    await client.post(f"{API}/subscriptions", json=browser.subscription(), headers=as_user(reader))

    sent = await client.post(
        f"{API}/test",
        json={"endpoint": browser.endpoint},
        headers=as_user(reader),
    )
    assert sent.status_code == 204
    assert len(push_service.requests) == 1
    message = browser.decrypt(push_service.requests[0].content)
    assert message["title"] == "Push работает"

    again = await client.post(
        f"{API}/test",
        json={"endpoint": browser.endpoint},
        headers=as_user(reader),
    )
    assert again.status_code == 429
    assert again.headers["Retry-After"] == "30"


async def test_probe_of_dead_subscription_removes_it(
    client: AsyncClient,
    session: AsyncSession,
    reader: User,
    vapid: VapidKeys,
    push_service: PushService,
) -> None:
    """Служба ответила «подписки нет» — устройство удаляется, читатель слышит отказ."""
    del vapid
    push_service.status = 410
    browser = Browser.new()
    await client.post(f"{API}/subscriptions", json=browser.subscription(), headers=as_user(reader))

    response = await client.post(
        f"{API}/test",
        json={"endpoint": browser.endpoint},
        headers=as_user(reader),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "push_rejected"
    assert await _count(session) == 0


async def test_push_categories_are_settings(client: AsyncClient, reader: User) -> None:
    """Категории push и колокольчик о статьях живут в обычных настройках."""
    response = await client.patch(
        "/api/v1/me/settings",
        json={"push_reactions": False, "post_notifications": False},
        headers=as_user(reader),
    )
    assert response.status_code == 200
    assert response.json()["push_reactions"] is False
    assert response.json()["push_replies"] is True
    assert response.json()["post_notifications"] is False
