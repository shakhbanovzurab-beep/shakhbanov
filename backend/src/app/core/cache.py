"""Клиент Redis: кэш, счётчики и лимитирование.

Клиент отдаётся функцией, а не глобальным именем. Импорт `from ... import redis`
копирует ссылку в модуль импортирующего, и подменить клиент — в тестах или при
переподключении — можно было бы только обойдя все такие модули поимённо.
"""

from typing import Final

from redis.asyncio import ConnectionPool, Redis

from app.core.config import settings

_pool: Final = ConnectionPool.from_url(
    str(settings.redis_dsn),
    decode_responses=True,
    max_connections=50,
)
_client: Redis = Redis(connection_pool=_pool)


def client() -> Redis:
    """Общий клиент поверх пула соединений."""
    return _client


def use(replacement: Redis) -> Redis:
    """Подменяет общий клиент и возвращает прежний. Нужен тестам."""
    global _client  # noqa: PLW0603 — один клиент на процесс
    previous = _client
    _client = replacement
    return previous


async def get_redis() -> Redis:
    """Зависимость FastAPI: общий клиент поверх пула соединений."""
    return _client


async def close_redis() -> None:
    """Закрывает пул при остановке приложения."""
    await _client.aclose()
    await _pool.aclose()
