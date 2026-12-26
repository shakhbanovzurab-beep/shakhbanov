"""Живой счётчик непрочитанных: публикация и подписка.

Опрос раз в минуту — компромисс, а не решение. Ответ на комментарий читатель
должен увидеть тогда, когда он пришёл, а не через минуту; при этом опрос
стоит запроса в минуту на каждую открытую вкладку, и большая часть этих
запросов возвращает то же число, что и предыдущий.

Канал — publish/subscribe Redis, а не JetStream. JetStream в проекте держит
поведенческую телеметрию: это долгоживущий поток с диском и сроком хранения в
месяц. Здесь нужно ровно обратное — эфемерная рассылка тем, кто подключён
прямо сейчас; уведомление, не доехавшее до закрытой вкладки, не теряется, оно
лежит в базе и приедет при следующем открытии.

Публикация никогда не роняет вызывающего. Уведомление уже записано в базу к
этому моменту; счётчик, не доехавший до вкладки, стоит минуты задержки, а
исключение стоило бы комментария, который не опубликовался.
"""

import json
from collections.abc import AsyncIterator
from contextlib import suppress
from typing import Final
from uuid import UUID

from redis.asyncio import Redis

from app.core import cache
from app.core.logging import get_logger

log = get_logger(__name__)

_PREFIX: Final = "notif:"

# Как часто в поток уходит комментарий-пульс. Прокси и мобильные операторы
# закрывают соединение, по которому долго ничего не идёт; шестьдесят секунд
# заметно меньше любого разумного порога простоя.
HEARTBEAT_SECONDS: Final = 25


def channel_of(user_id: UUID) -> str:
    """Канал читателя: на него подписаны только его собственные вкладки."""
    return f"{_PREFIX}{user_id}"


async def publish_unread(user_id: UUID, unread: int) -> None:
    """Сообщает открытым вкладкам читателя новое число непрочитанных."""
    try:
        await cache.client().publish(channel_of(user_id), json.dumps({"unread": unread}))
    except Exception as exc:  # noqa: BLE001 — канал не важнее записанного события
        log.warning("unread_publish_failed", error=type(exc).__name__)


async def watch_unread(user_id: UUID) -> AsyncIterator[int | None]:
    """Числа непрочитанных по мере их изменения; `None` — пауза без событий.

    Своё соединение на подписчика — таково устройство publish/subscribe в
    Redis: соединение в режиме подписки не обслуживает обычные команды и
    вернуть его в общий пул нельзя. Соединение закрывается в `finally`, каким
    бы способом ни оборвался поток: разорванная вкладка не должна оставлять
    после себя открытый сокет.
    """
    connection: Redis = cache.client().client()
    pubsub = connection.pubsub()
    try:
        await pubsub.subscribe(channel_of(user_id))
        while True:
            message = await pubsub.get_message(
                ignore_subscribe_messages=True,
                timeout=HEARTBEAT_SECONDS,
            )
            if message is None:
                # Тишина за окно ожидания: отдаём управление, чтобы вызывающий
                # успел послать пульс и заметить закрытое соединение.
                yield None
                continue
            unread = _unread_of(message.get("data"))
            if unread is not None:
                yield unread
    finally:
        # `PubSub.aclose` в redis-py объявлен без аннотаций; для строгой
        # проверки это вызов нетипизированной функции, а вызвать его надо.
        with suppress(Exception):
            await pubsub.aclose()  # type: ignore[no-untyped-call]
        with suppress(Exception):
            await connection.aclose()


def _unread_of(raw: object) -> int | None:
    """Число из сообщения канала; мусор игнорируется."""
    if not isinstance(raw, str):
        return None
    try:
        payload = json.loads(raw)
    except ValueError:
        return None
    unread = payload.get("unread") if isinstance(payload, dict) else None
    return unread if isinstance(unread, int) else None
