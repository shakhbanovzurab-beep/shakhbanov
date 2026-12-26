"""Отправка пачки адресов по протоколу IndexNow с повторами.

Один POST в общий узел `api.indexnow.org`: участники протокола (Bing,
Яндекс, Seznam, Naver, Yep) обмениваются присланным сами, и слать каждому
отдельно протокол не требует. Адрес узла — константа, а не настройка:
настраиваемый адрес означал бы возможность увести ключ на чужой сервер одной
переменной окружения.
"""

import asyncio
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Final

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.features.seo.indexnow.guard import origin

log = get_logger(__name__)

ENDPOINT: Final = "https://api.indexnow.org/indexnow"
# Потолок протокола на один запрос.
MAX_URLS_PER_REQUEST: Final = 10_000
# 200 — принято и проверено, 202 — принято, ключ проверяется позже.
ACCEPTED: Final = frozenset({200, 202})
# Повторять имеет смысл только то, что зависит от времени: перегрузку и сбои
# узла. 400, 403 и 422 — ошибка в запросе или в ключе, и повтор того же
# запроса даст тот же ответ.
RETRYABLE: Final = frozenset({429, 500, 502, 503, 504})
MAX_ATTEMPTS: Final = 3
BACKOFF_SECONDS: Final = 2.0
# Дольше двух минут прогон не ждёт: неотправленное останется в очереди, и
# следующий прогон по расписанию попробует снова.
MAX_WAIT_SECONDS: Final = 120.0
ERROR_TEXT_LIMIT: Final = 200

type Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class Delivery:
    """Чем закончилась отправка одной пачки."""

    accepted: bool
    status: int | None
    attempts: int
    error: str | None = None
    # Отказ, который не пройдёт сам: ключ не принят, адреса не того хоста.
    rejected: bool = False


def _payload(key: str, urls: list[str]) -> dict[str, object]:
    """Тело запроса по протоколу."""
    return {
        "host": settings.indexnow_host,
        "key": key,
        "keyLocation": f"{origin()}/{key}.txt",
        "urlList": urls,
    }


def _wait(response: httpx.Response | None, attempt: int) -> float:
    """Пауза перед повтором: `Retry-After` узла или экспонента с разбросом."""
    if response is not None:
        raw = str(response.headers.get("retry-after", ""))
        if raw.isdigit():
            return min(float(raw), MAX_WAIT_SECONDS)
    jitter = secrets.randbelow(1000) / 1000
    delay: float = BACKOFF_SECONDS * 4.0 ** (attempt - 1) + jitter
    return min(delay, MAX_WAIT_SECONDS)


async def submit(
    client: httpx.AsyncClient,
    key: str,
    urls: list[str],
    *,
    sleep: Sleep = asyncio.sleep,
) -> Delivery:
    """Отправляет до десяти тысяч адресов одним запросом, повторяя временные сбои."""
    if len(urls) > MAX_URLS_PER_REQUEST:
        raise ValueError(f"в одном запросе не больше {MAX_URLS_PER_REQUEST} адресов")
    payload = _payload(key, urls)
    status: int | None = None
    error: str | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        response: httpx.Response | None = None
        try:
            response = await client.post(ENDPOINT, json=payload)
        except httpx.HTTPError as exc:
            status, error = None, f"сеть: {type(exc).__name__}"
        else:
            status = response.status_code
            if status in ACCEPTED:
                log.info("indexnow_submitted", urls=len(urls), status=status, attempt=attempt)
                return Delivery(accepted=True, status=status, attempts=attempt)
            error = f"{status}: {response.text[:ERROR_TEXT_LIMIT]}"
            if status not in RETRYABLE:
                log.error("indexnow_rejected", urls=len(urls), status=status, error=error)
                return Delivery(
                    accepted=False, status=status, attempts=attempt, error=error, rejected=True
                )
        if attempt < MAX_ATTEMPTS:
            pause = _wait(response, attempt)
            log.warning("indexnow_retry", status=status, attempt=attempt, wait=pause)
            await sleep(pause)
    log.warning("indexnow_failed", urls=len(urls), status=status, error=error)
    return Delivery(accepted=False, status=status, attempts=MAX_ATTEMPTS, error=error)
