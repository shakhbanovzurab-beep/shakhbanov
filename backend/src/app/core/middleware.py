"""Сквозные слои запроса: идентификатор, журнал доступа и потолок тела.

Раньше в приложении не было ни одного собственного middleware, кроме сжатия и
CORS. Следствий два. Во-первых, у запроса не было идентификатора: одну
пользовательскую ошибку нельзя было проследить через прокси, Next.js, API и
базу — склеивать записи было не по чему. Во-вторых, тело запроса ничем не
ограничивалось: ни прокси, ни приложение не отказывали в гигабайтном POST.

Слои написаны на голом ASGI, а не на `BaseHTTPMiddleware`. Последний
оборачивает ответ в очередь и ломает потоковую отдачу, а ответ агента Leo
уходит именно потоком: любая буферизация превращает посимвольную выдачу в
паузу до конца ответа.
"""

import json
import time
from typing import Final
from uuid import uuid4

import structlog
from fastapi import FastAPI
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import AuthenticationError
from app.core.logging import get_logger
from app.core.metrics import observe_request
from app.core.net import resolve_client_ip
from app.core.ratelimit import IDENTITY_STATE_ATTR
from app.core.security import TokenType, decode_token

log = get_logger(__name__)

REQUEST_ID_HEADER: Final = "x-request-id"
# Максимальная длина принимаемого идентификатора. Он приходит снаружи и уходит
# в каждую строку журнала: без потолка одна строка заголовка раздувает лог.
MAX_REQUEST_ID_LENGTH: Final = 64

# Потолок тела для обычных запросов. Загрузка файла живёт по своей квоте и
# проверяется отдельно; всё остальное — это JSON, и мегабайта ему довольно.
DEFAULT_MAX_BODY_BYTES: Final = 1 * 1024 * 1024
# Потолок для маршрута загрузки: тот же, что в MediaService.
UPLOAD_MAX_BODY_BYTES: Final = 25 * 1024 * 1024
_UPLOAD_PATH_MARKER: Final = "/media/upload"
# Файл цифрового материала: архивы с кодом и наборы данных весят сотни
# мегабайт. Только для админки и только под этим префиксом; точный предел
# держит сам слайс (`PRODUCT_FILE_MAX_MB`), здесь — потолок сверху.
PRODUCT_UPLOAD_MAX_BODY_BYTES: Final = 512 * 1024 * 1024
_PRODUCT_UPLOAD_PREFIX: Final = "/admin/shop/uploads/"

_ACCESS_COOKIE: Final = "shk_access"
_BEARER: Final = "bearer"
_HTTP: Final = "http"


def _incoming_request_id(headers: Headers) -> str:
    """Идентификатор из заголовка прокси или новый.

    Значение приходит извне, поэтому чистится и обрезается: в журнал уходит
    только то, что заведомо не сломает его разбор.
    """
    raw = headers.get(REQUEST_ID_HEADER, "")
    cleaned = "".join(ch for ch in raw if ch.isalnum() or ch in "-_")[:MAX_REQUEST_ID_LENGTH]
    return cleaned or uuid4().hex


def _bearer_token(headers: Headers) -> str | None:
    """Access-токен из заголовка Authorization."""
    header = headers.get("authorization")
    if not header:
        return None
    scheme, _, value = header.partition(" ")
    return value.strip() if scheme.lower() == _BEARER and value.strip() else None


def _cookie_token(headers: Headers) -> str | None:
    """Access-токен из cookie."""
    raw = headers.get("cookie")
    if not raw:
        return None
    for chunk in raw.split(";"):
        name, _, value = chunk.strip().partition("=")
        if name == _ACCESS_COOKIE and value:
            return value
    return None


def subject_of(headers: Headers) -> str | None:
    """Идентификатор аккаунта из access-токена, без обращения к базе.

    Нужен двум потребителям: журналу и счётчику обращений. Оба выполняются до
    зависимостей маршрута, поэтому пользователя из `Depends` здесь ещё нет, а
    проверка подписи стоит десятки микросекунд и базу не трогает.
    """
    token = _bearer_token(headers) or _cookie_token(headers)
    if not token:
        return None
    try:
        payload = decode_token(token, TokenType.ACCESS)
    except AuthenticationError:
        return None
    subject = payload.get("sub")
    return str(subject) if subject else None


class RequestContextMiddleware:
    """Присваивает запросу идентификатор и пишет журнал доступа."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != _HTTP:
            await self._app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        request_id = _incoming_request_id(headers)
        subject = subject_of(headers)
        peer = scope.get("client")
        state = scope.setdefault("state", {})
        state[IDENTITY_STATE_ATTR] = subject

        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            **({"user_id": subject} if subject else {}),
        )
        started = time.perf_counter()
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self._app(scope, receive, send_wrapper)
        finally:
            elapsed = time.perf_counter() - started
            method = str(scope.get("method", ""))
            template = _route_template(scope)
            observe_request(method, template, status_code, elapsed)
            log.info(
                "request",
                method=method,
                # Только путь: строка запроса несёт токены из писем и поисковые
                # запросы читателей, и журналу они не нужны.
                path=scope.get("path"),
                route=template,
                status=status_code,
                duration_ms=round(elapsed * 1000, 2),
                client_ip=resolve_client_ip(headers, peer[0] if peer else None),
            )
            structlog.contextvars.clear_contextvars()


def _route_template(scope: Scope) -> str:
    """Шаблон маршрута вместо конкретного пути.

    В метриках нужен `/api/v1/posts/{slug}`, а не адрес каждой статьи: иначе
    у счётчика появляется по временному ряду на материал, и хранилище метрик
    ложится раньше, чем сайт.
    """
    route = scope.get("route")
    path_format = getattr(route, "path_format", None)
    if isinstance(path_format, str):
        return path_format
    return "unmatched"


class BodySizeLimitMiddleware:
    """Отклоняет слишком большое тело запроса до того, как оно попадёт в память.

    Проверяются оба случая. Заявленный `Content-Length` отсекается сразу, ещё
    до чтения. Потоковое тело без длины считается по мере поступления и
    обрывается на превышении: иначе `chunked`-загрузка обходила бы проверку,
    заполняя сначала диск контейнера, а потом память.
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != _HTTP:
            await self._app(scope, receive, send)
            return

        limit = _limit_for_path(str(scope.get("path", "")))
        declared = Headers(scope=scope).get("content-length")
        if declared and declared.isdigit() and int(declared) > limit:
            await _reject_too_large(send, limit)
            return

        received = 0

        async def guarded_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise BodyTooLargeError(limit)
            return message

        try:
            await self._app(scope, guarded_receive, send)
        except BodyTooLargeError:
            await _reject_too_large(send, limit)


class BodyTooLargeError(Exception):
    """Внутренний сигнал о превышении потолка тела."""

    def __init__(self, limit: int) -> None:
        super().__init__(limit)
        self.limit = limit


def _limit_for_path(path: str) -> int:
    """Потолок тела для маршрута."""
    if path.endswith(_UPLOAD_PATH_MARKER):
        return UPLOAD_MAX_BODY_BYTES
    if _PRODUCT_UPLOAD_PREFIX in path:
        return PRODUCT_UPLOAD_MAX_BODY_BYTES
    return DEFAULT_MAX_BODY_BYTES


async def _reject_too_large(send: Send, limit: int) -> None:
    """Отдаёт 413 в том же формате, что и остальные ошибки приложения."""
    megabytes = limit // 1024 // 1024
    payload = {
        "error": {
            "code": "payload_too_large",
            "message": f"Тело запроса больше {megabytes} МБ",
        },
    }
    body = json.dumps(payload, ensure_ascii=False).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(body)).encode()),
            ],
        },
    )
    await send({"type": "http.response.body", "body": body})


def install(app: FastAPI) -> None:
    """Ставит сквозные слои.

    `add_middleware` кладёт слой снаружи предыдущего, поэтому потолок тела
    добавляется последним и оказывается самым внешним: гигантский запрос
    отсекается до того, как его увидит журнал и всё остальное.
    """
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(BodySizeLimitMiddleware)
