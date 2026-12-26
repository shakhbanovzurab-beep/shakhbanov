"""Ограничение частоты обращений.

До этих проверок лимитов в системе не было ни на одном эндпоинте — ни в
приложении, ни на прокси. Единственными счётчиками были попытки кода из письма
и дневная норма вопросов агенту, и оба считали объекты, а не запросы.

Счётчик проверяется на настоящем Redis (см. фикстуру `redis_client`):
скользящее окно — это Lua-скрипт поверх отсортированного множества, и на
заглушке в памяти его семантика не воспроизводится.
"""

import asyncio

import pytest
from httpx import AsyncClient
from redis.asyncio import Redis

from app.core.config import settings
from app.core.errors import RateLimitedError
from app.core.ratelimit import WINDOW_SECONDS, RateLimiter, Scope

API = "/api/v1"


@pytest.fixture(autouse=True)
def _limits_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Лимиты включены и низкие: тест не должен слать сотню запросов."""
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_auth_per_minute", 3)
    monkeypatch.setattr(settings, "rate_limit_search_per_minute", 3)
    monkeypatch.setattr(settings, "rate_limit_write_per_minute", 3)


async def test_window_allows_up_to_the_limit(redis_client: Redis) -> None:
    limiter = RateLimiter(redis_client)

    verdicts = [await limiter.hit(Scope.AUTH, "ip:1.2.3.4", 3) for _ in range(4)]

    assert [item.allowed for item in verdicts] == [True, True, True, False]
    assert verdicts[2].remaining == 0


async def test_limit_is_per_identity(redis_client: Redis) -> None:
    """Один исчерпавший лимит не мешает остальным."""
    limiter = RateLimiter(redis_client)
    for _ in range(3):
        await limiter.hit(Scope.AUTH, "ip:1.1.1.1", 3)

    blocked = await limiter.hit(Scope.AUTH, "ip:1.1.1.1", 3)
    other = await limiter.hit(Scope.AUTH, "ip:2.2.2.2", 3)

    assert not blocked.allowed
    assert other.allowed


async def test_scopes_are_counted_separately(redis_client: Redis) -> None:
    """Исчерпанный вход не закрывает поиск."""
    limiter = RateLimiter(redis_client)
    for _ in range(3):
        await limiter.hit(Scope.AUTH, "ip:3.3.3.3", 3)

    assert not (await limiter.hit(Scope.AUTH, "ip:3.3.3.3", 3)).allowed
    assert (await limiter.hit(Scope.SEARCH, "ip:3.3.3.3", 3)).allowed


async def test_simultaneous_requests_do_not_leak_past_the_limit(redis_client: Redis) -> None:
    """Одновременные обращения считаются атомарно.

    Подрезка старых отметок, подсчёт оставшихся и добавление новой выполняются
    одним скриптом на стороне Redis. Раздельными командами лимит протекал бы
    ровно под нагрузкой — то есть тогда, когда он нужен.
    """
    limiter = RateLimiter(redis_client)

    verdicts = await asyncio.gather(
        *(limiter.hit(Scope.AUTH, "ip:4.4.4.4", 5) for _ in range(20)),
    )

    assert sum(1 for item in verdicts if item.allowed) == 5


async def test_retry_after_is_bounded_by_the_window(redis_client: Redis) -> None:
    """Клиенту сообщается, когда повторять."""
    limiter = RateLimiter(redis_client)
    for _ in range(3):
        await limiter.hit(Scope.AUTH, "ip:5.5.5.5", 3)

    verdict = await limiter.hit(Scope.AUTH, "ip:5.5.5.5", 3)

    assert 0 < verdict.retry_after_seconds <= WINDOW_SECONDS


async def test_auth_fails_closed_when_storage_is_down() -> None:
    """Недоступный Redis не открывает перебор пароля.

    Для входа отказ закрытый: без счётчика попыток перебор снова бесплатен, а
    вход — не та функция, ради доступности которой стоит снимать защиту. Так
    же ведёт себя проверка Turnstile на тех же эндпоинтах.
    """
    broken: Redis = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.05)
    limiter = RateLimiter(broken)

    with pytest.raises(RateLimitedError) as exc:
        await limiter.hit(Scope.AUTH, "ip:6.6.6.6", 3)

    assert exc.value.code == "rate_limit_unavailable"
    await broken.aclose()


async def test_reads_fail_open_when_storage_is_down() -> None:
    """Сбой кэша не гасит чтение сайта."""
    broken: Redis = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.05)
    limiter = RateLimiter(broken)

    verdict = await limiter.hit(Scope.SEARCH, "ip:7.7.7.7", 3)

    assert verdict.allowed
    await broken.aclose()


# --- Поведение по HTTP ---


async def test_login_is_throttled(client: AsyncClient) -> None:
    """Перебор пароля упирается в счётчик, а не в терпение нападающего."""
    payload = {"email": "victim@example.com", "password": "Пароль-1!"}

    codes = [
        (await client.post(f"{API}/auth/login", json=payload)).status_code for _ in range(4)
    ]

    assert codes[-1] == 429


async def test_throttled_response_says_when_to_retry(client: AsyncClient) -> None:
    """429 без Retry-After заставляет вежливый клиент гадать."""
    payload = {"email": "victim2@example.com", "password": "Пароль-1!"}
    for _ in range(3):
        await client.post(f"{API}/auth/login", json=payload)

    response = await client.post(f"{API}/auth/login", json=payload)

    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0
    assert response.json()["error"]["code"] == "rate_limited"


async def test_search_is_throttled(client: AsyncClient) -> None:
    """Дорогое чтение тоже под счётчиком."""
    codes = [(await client.get(f"{API}/search/?q=тест")).status_code for _ in range(4)]

    assert codes[-1] == 429


async def test_disabled_limits_let_everything_through(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Рубильник выключает счётчик целиком: локальная разработка не должна упираться."""
    monkeypatch.setattr(settings, "rate_limit_enabled", False)

    codes = [(await client.get(f"{API}/search/?q=тест")).status_code for _ in range(6)]

    assert 429 not in codes
