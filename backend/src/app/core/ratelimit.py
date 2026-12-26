"""Ограничение частоты обращений.

До этого модуля лимитов в системе не было ни на одном эндпоинте — ни в
приложении, ни на прокси. Вход, регистрация, комментарии, загрузки, поиск,
телеметрия и диалог с моделью принимали запросы с той скоростью, с какой их
успевали присылать.

Счётчик — скользящее окно на отсортированном множестве Redis. Фиксированное
окно проще, но пропускает двойную норму на стыке двух окон: девятнадцать
попыток в последнюю секунду минуты и ещё двадцать в первую секунду следующей.
Для входа это разница между «двадцать попыток в минуту» и «сорок».

Скрипт исполняется на стороне Redis одним вызовом: подрезка старых отметок,
подсчёт оставшихся и добавление новой обязаны быть атомарными, иначе под
нагрузкой лимит протекает ровно тогда, когда он нужен.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
from time import time
from typing import Annotated, Final
from uuid import uuid4

from fastapi import Depends, Request
from redis.asyncio import Redis

from app.core.cache import get_redis
from app.core.config import settings
from app.core.errors import RateLimitedError
from app.core.logging import get_logger
from app.core.metrics import observe_rate_limited
from app.core.net import client_ip
from app.core.telegram import report_abuse

log = get_logger(__name__)

_PREFIX: Final = "rl:"
WINDOW_SECONDS: Final = 60

# KEYS[1] — ключ окна. ARGV: сейчас (мс), длина окна (мс), лимит, метка запроса.
# Возвращает: [разрешено (0/1), сколько осталось, через сколько мс повторять].
_SCRIPT: Final = """
local key    = KEYS[1]
local now    = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit  = tonumber(ARGV[3])
local member = ARGV[4]

redis.call('ZREMRANGEBYSCORE', key, 0, now - window)
local used = redis.call('ZCARD', key)
if used >= limit then
  local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  local retry = window
  if oldest[2] then
    retry = math.ceil(tonumber(oldest[2]) + window - now)
  end
  if retry < 1 then retry = 1 end
  return {0, 0, retry}
end
redis.call('ZADD', key, now, member)
redis.call('PEXPIRE', key, window)
return {1, limit - used - 1, 0}
"""


class Scope(StrEnum):
    """Группа эндпоинтов с общим порогом.

    Порог задаётся группой, а не эндпоинтом: у вход-регистрация-ссылка одна
    цена злоупотребления, и разводить им три настройки — значит гарантировать,
    что однажды они разъедутся.
    """

    AUTH = "auth"
    WRITE = "write"
    SEARCH = "search"
    EVENTS = "events"
    LEO = "leo"
    LAB = "lab"
    # Прочие аутентифицированные чтения: личные ленты кабинета. Порог здесь
    # высокий и нужен не против злоупотребления паролем, а против одного
    # аккаунта, который в цикле тянет свою ленту избранного вместе с
    # карточками материалов.
    GLOBAL = "global"


# Отказ при недоступном Redis. Для входа он закрытый: без счётчика попыток
# перебор пароля снова становится бесплатным, а вход — не та функция, ради
# доступности которой стоит снимать защиту. Так же ведёт себя проверка
# Turnstile на тех же эндпоинтах, и вести их по-разному было бы странно.
# Для остальных групп отказ открытый: сбой кэша не должен гасить чтение сайта.
_FAIL_CLOSED: Final[frozenset[Scope]] = frozenset({Scope.AUTH})


def limit_for(scope: Scope) -> int:
    """Порог обращений в минуту для группы."""
    return {
        Scope.AUTH: settings.rate_limit_auth_per_minute,
        Scope.WRITE: settings.rate_limit_write_per_minute,
        Scope.SEARCH: settings.rate_limit_search_per_minute,
        Scope.EVENTS: settings.rate_limit_events_per_minute,
        Scope.LEO: settings.rate_limit_leo_per_minute,
        Scope.LAB: settings.rate_limit_lab_per_minute,
        Scope.GLOBAL: settings.rate_limit_global_per_minute,
    }[scope]


@dataclass(frozen=True, slots=True)
class Verdict:
    """Решение по одному обращению."""

    allowed: bool
    remaining: int
    retry_after_seconds: int


class RateLimiter:
    """Счётчик обращений поверх Redis."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def hit(self, scope: Scope, identity: str, limit: int) -> Verdict:
        """Учитывает обращение и говорит, пропускать ли его."""
        now_ms = int(time() * 1000)
        window_ms = WINDOW_SECONDS * 1000
        key = f"{_PREFIX}{scope.value}:{identity}"
        # Метка обязана быть уникальной у каждого обращения. Отсортированное
        # множество хранит элементы, а не события: две записи с одинаковым
        # именем — это одна запись, и лимит перестал бы считать вовсе, стоило
        # двум запросам прийти в одну миллисекунду.
        member = f"{now_ms}-{uuid4().hex}"
        try:
            raw = await self._redis.eval(
                _SCRIPT,
                1,
                key,
                str(now_ms),
                str(window_ms),
                str(limit),
                member,
            )
        except Exception as exc:
            log.warning("rate_limit_unavailable", scope=scope.value, error=type(exc).__name__)
            if scope in _FAIL_CLOSED:
                raise RateLimitedError.after(
                    WINDOW_SECONDS,
                    "Проверка недоступна, попробуйте позже",
                    code="rate_limit_unavailable",
                ) from exc
            return Verdict(allowed=True, remaining=limit, retry_after_seconds=0)

        allowed, remaining, retry_ms = (int(item) for item in raw)
        return Verdict(
            allowed=bool(allowed),
            remaining=remaining,
            retry_after_seconds=(retry_ms + 999) // 1000,
        )


async def get_limiter(redis: Annotated[Redis, Depends(get_redis)]) -> RateLimiter:
    """Зависимость FastAPI: счётчик на общем клиенте Redis."""
    return RateLimiter(redis)


LimiterDep = Annotated[RateLimiter, Depends(get_limiter)]

# Ключ, по которому считаются обращения аутентифицированного посетителя.
# Ставится middleware'ом контекста запроса: зависимость лимита выполняется
# раньше, чем разбор токена, и сама пользователя не знает.
IDENTITY_STATE_ATTR: Final = "rate_limit_identity"


def identity_of(request: Request) -> str:
    """Кто именно обращается: аккаунт, если известен, иначе адрес.

    Аккаунт важнее адреса: за одним адресом сидит офис или мобильный оператор,
    и лимит по адресу наказал бы их всех за одного. Адрес остаётся тем, чем он
    и является, — единственным различением для гостя.
    """
    known: str | None = getattr(request.state, IDENTITY_STATE_ATTR, None)
    if known:
        return f"u:{known}"
    return f"ip:{client_ip(request) or 'unknown'}"


def rate_limit(scope: Scope) -> Callable[[Request, RateLimiter], Awaitable[None]]:
    """Строит зависимость, ограничивающую частоту обращений к группе."""

    async def dependency(request: Request, limiter: LimiterDep) -> None:
        if not settings.rate_limit_enabled:
            return
        identity = identity_of(request)
        verdict = await limiter.hit(scope, identity, limit_for(scope))
        if not verdict.allowed:
            observe_rate_limited(scope.value)
            log.info("rate_limited", scope=scope.value, path=request.url.path)
            # Владельцу сообщается не об отказе, а о серии отказов: счётчик
            # внутри `report_abuse` пропускает одно сообщение на окно, иначе
            # первый же сканер залил бы канал.
            await report_abuse(
                "rate_limit",
                identity=f"{scope.value}/{identity}",
                detail=f"Путь: {request.url.path}",
            )
            raise RateLimitedError.after(
                verdict.retry_after_seconds,
                "Слишком часто. Попробуйте чуть позже.",
            )

    return dependency


AuthRateLimit = Depends(rate_limit(Scope.AUTH))
# Личные чтения кабинета. Группа была объявлена с самого начала и не
# применялась нигде: ленты кабинета собирают карточки материалов и оставались
# единственными эндпоинтами приложения вовсе без ограничения частоты.
ReadRateLimit = Depends(rate_limit(Scope.GLOBAL))
WriteRateLimit = Depends(rate_limit(Scope.WRITE))
SearchRateLimit = Depends(rate_limit(Scope.SEARCH))
EventsRateLimit = Depends(rate_limit(Scope.EVENTS))
LeoRateLimit = Depends(rate_limit(Scope.LEO))
LabRateLimit = Depends(rate_limit(Scope.LAB))
