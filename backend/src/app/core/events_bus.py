"""Шина событий на NATS JetStream: поведенческая телеметрия для RecSys."""

from types import TracebackType
from typing import Any, Self

import nats
from nats.aio.client import Client as NatsClient
from nats.js import JetStreamContext
from nats.js.api import RetentionPolicy, StorageType, StreamConfig

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)

BEHAVIOR_STREAM = "behavior"
BEHAVIOR_SUBJECT_PREFIX = "behavior"
CONNECT_TIMEOUT_SECONDS = 2
MAX_RECONNECT_ATTEMPTS = 5
STREAM_MAX_AGE_SECONDS = 60 * 60 * 24 * 30


class EventBus:
    """Тонкая обёртка над JetStream с ленивым подключением."""

    def __init__(self) -> None:
        self._nc: NatsClient | None = None
        self._js: JetStreamContext | None = None

    async def connect(self) -> None:
        """Подключается к NATS и гарантирует существование потока событий.

        Недоступность шины не должна ронять приложение: телеметрия ценна,
        но менее важна, чем ответ читателю. Ошибка логируется, попытка
        повторится при следующей публикации.
        """
        if self._nc is not None:
            return
        try:
            self._nc = await nats.connect(
                settings.nats_url,
                name=settings.project_name,
                connect_timeout=CONNECT_TIMEOUT_SECONDS,
                max_reconnect_attempts=MAX_RECONNECT_ATTEMPTS,
                allow_reconnect=True,
            )
            self._js = self._nc.jetstream()
            await self._js.add_stream(
                StreamConfig(
                    name=BEHAVIOR_STREAM,
                    subjects=[f"{BEHAVIOR_SUBJECT_PREFIX}.>"],
                    retention=RetentionPolicy.LIMITS,
                    storage=StorageType.FILE,
                    max_age=STREAM_MAX_AGE_SECONDS,
                ),
            )
        except Exception as exc:  # noqa: BLE001 — шина не критична для запроса
            log.warning("event_bus_unavailable", url=settings.nats_url, error=str(exc))
            self._nc = None
            self._js = None

    async def publish(
        self,
        subject: str,
        payload: bytes,
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Публикует событие; при обрыве соединения не роняет пользовательский запрос."""
        if self._js is None:
            await self.connect()
        if self._js is None:
            return  # шина недоступна — событие теряем осознанно
        try:
            await self._js.publish(subject, payload, headers=headers)
        except Exception as exc:  # noqa: BLE001 — телеметрия не важнее ответа пользователю
            log.warning("event_publish_failed", subject=subject, error=str(exc))

    async def close(self) -> None:
        """Дренирует и закрывает соединение."""
        if self._nc is None:
            return
        try:
            await self._nc.drain()
        except Exception as exc:  # noqa: BLE001 — гасимся молча при остановке
            log.warning("event_bus_close_failed", error=str(exc))
        finally:
            self._nc = None
            self._js = None

    async def __aenter__(self) -> Self:
        await self.connect()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.close()


event_bus = EventBus()


async def get_event_bus() -> EventBus:
    """Зависимость FastAPI: общая шина событий."""
    return event_bus


def subject_for(event_name: str, **_: Any) -> str:
    """Строит subject вида `behavior.post_view`."""
    return f"{BEHAVIOR_SUBJECT_PREFIX}.{event_name}"
