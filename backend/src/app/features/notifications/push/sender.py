"""Отправка одного зашифрованного сообщения в службу доставки.

Адрес подписки присылает браузер, то есть клиент, — и сервер затем сам
делает на него POST. Без ограничения это готовый SSRF: «подписка» на
`http://redis:6379/` превратила бы воркер в прокси во внутреннюю сеть.
Поэтому адрес принимается только `https` на 443-м порту и только у служб
доставки, которые существуют на самом деле. Браузер на неизвестной службе
получит внятный отказ при подписке, а не тишину при отправке.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from urllib.parse import urlsplit

import httpx

from app.core.config import settings
from app.features.notifications.push.crypto import encrypt
from app.features.notifications.push.keys import vapid
from app.features.notifications.push.message import PushMessage

# Службы доставки браузеров: Chrome и большинство браузеров на Chromium —
# FCM, Firefox — autopush, Safari — APNs для веба, Edge — WNS. Браузер на
# другой службе получит отказ при подписке; добавить службу — строкой здесь,
# проверив её адрес по документации браузера.
_SERVICE_HOSTS: Final = (
    "fcm.googleapis.com",
    "push.services.mozilla.com",
    "push.apple.com",
    "notify.windows.com",
)
MAX_ENDPOINT_LENGTH: Final = 1024
# Сколько ждём ответа службы. Её ответ — только квитанция о приёме, а не о
# показе; десять секунд — с запасом на медленный узел.
TIMEOUT_SECONDS: Final = 10.0
# Предел тела у служб — 4096 байт после шифрования. Заголовок записи и тег
# AES-GCM занимают 103 байта.
MAX_PLAINTEXT: Final = 3800
_HTTP_SERVER_ERROR: Final = 500


class Outcome(StrEnum):
    """Что делать с доставкой после ответа службы."""

    SENT = "sent"
    # Подписки больше нет (404/410): удалить устройство.
    GONE = "gone"
    # Служба занята или недоступна (429/5xx, сеть): повторить позже.
    RETRY = "retry"
    # Отказ, который повтор не исправит (400/401/403/413).
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class Result:
    """Итог одной отправки без персональных данных: только код и класс."""

    outcome: Outcome
    detail: str
    retry_after: float | None = None


def is_push_service(endpoint: str) -> bool:
    """Адрес подписки принадлежит известной службе доставки."""
    if len(endpoint) > MAX_ENDPOINT_LENGTH:
        return False
    try:
        parts = urlsplit(endpoint)
        port = parts.port
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or port not in {None, 443} or parts.username or parts.password:
        return False
    return any(host == known or host.endswith(f".{known}") for known in _SERVICE_HOSTS)


def _retry_after(response: httpx.Response) -> float | None:
    """Пауза, о которой попросила служба, — если она число секунд."""
    raw = response.headers.get("retry-after")
    try:
        return float(raw) if raw else None
    except ValueError:
        return None


async def send(
    client: httpx.AsyncClient,
    endpoint: str,
    keys: tuple[str, str],
    message: PushMessage,
) -> Result:
    """Шифрует сообщение для устройства и отдаёт его службе доставки."""
    if not is_push_service(endpoint):
        return Result(Outcome.GONE, "endpoint_not_allowed")
    plaintext = message.encode()
    if len(plaintext) > MAX_PLAINTEXT:
        return Result(Outcome.REJECTED, "payload_too_large")
    p256dh, auth = keys
    headers = {
        "Authorization": vapid().authorization(endpoint, settings.vapid_subject),
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(message.ttl),
        "Urgency": message.urgency,
    }
    if message.topic:
        headers["Topic"] = message.topic
    try:
        response = await client.post(
            endpoint,
            content=encrypt(plaintext, p256dh, auth),
            headers=headers,
        )
    except httpx.HTTPError as exc:
        return Result(Outcome.RETRY, type(exc).__name__)
    return classify(response)


def classify(response: httpx.Response) -> Result:
    """Решение по коду ответа службы доставки."""
    code = response.status_code
    detail = f"http_{code}"
    if response.is_success:
        return Result(Outcome.SENT, detail)
    if code in {404, 410}:
        return Result(Outcome.GONE, detail)
    if code == httpx.codes.TOO_MANY_REQUESTS or code >= _HTTP_SERVER_ERROR:
        return Result(Outcome.RETRY, detail, _retry_after(response))
    return Result(Outcome.REJECTED, detail)


def new_client() -> httpx.AsyncClient:
    """Клиент на один проход очереди: соединения со службой переиспользуются.

    Перенаправления выключены: служба доставки не перенаправляет, а
    перенаправление увело бы запрос мимо проверки адреса.
    """
    return httpx.AsyncClient(
        timeout=TIMEOUT_SECONDS,
        follow_redirects=False,
        limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
    )
