"""Контекст запроса: устройство, страна, язык и идентификатор посетителя.

Эти поля попадают в каждое поведенческое событие и служат признаками
для user-башни, поэтому извлекаются один раз на запрос.
"""

from dataclasses import dataclass
from typing import Annotated
from urllib.parse import urlparse

from fastapi import Depends, Request
from user_agents import parse as parse_user_agent

from app.core.net import client_ip
from app.shared.anonymous import ANONYMOUS_COOKIE
from app.shared.enums import DeviceType, Locale

_COUNTRY_HEADERS = (
    "cf-ipcountry",
    "x-vercel-ip-country",
    "x-geo-country",
    "x-country-code",
)
_REGION_HEADERS = ("x-vercel-ip-country-region", "x-geo-region")


@dataclass(frozen=True, slots=True)
class RequestContext:
    """Неизменяемый снимок обстоятельств запроса."""

    locale: Locale
    device_type: DeviceType
    os_family: str | None
    browser_family: str | None
    country: str | None
    region: str | None
    referrer_host: str | None
    utm_source: str | None
    anonymous_id: str | None
    session_id: str
    ip_address: str | None
    user_agent: str | None


def _detect_locale(request: Request) -> Locale:
    """Язык версии сайта, с которой пришёл запрос.

    Только явный: заголовок `x-locale` или параметр `locale`. Язык — сегмент
    адреса страницы (`/en/...`), а не настройка браузера, поэтому
    `Accept-Language` здесь не читается. Угадывание по нему давало русскому
    читателю с английским браузером английские карточки и английского Leo на
    русской странице. Без явного языка — русский: это версия без префикса.
    """
    explicit = request.headers.get("x-locale") or request.query_params.get("locale")
    if explicit and explicit.lower().startswith("en"):
        return Locale.EN
    return Locale.RU


def _detect_device(user_agent: str | None) -> tuple[DeviceType, str | None, str | None]:
    """Разбирает User-Agent в тип устройства, ОС и браузер."""
    if not user_agent:
        return DeviceType.UNKNOWN, None, None
    ua = parse_user_agent(user_agent)
    if ua.is_bot:
        device = DeviceType.BOT
    elif ua.is_tablet:
        device = DeviceType.TABLET
    elif ua.is_mobile:
        device = DeviceType.MOBILE
    elif ua.is_pc:
        device = DeviceType.DESKTOP
    else:
        device = DeviceType.UNKNOWN
    return device, ua.os.family or None, ua.browser.family or None


def _first_header(request: Request, names: tuple[str, ...]) -> str | None:
    """Возвращает первое непустое значение из списка заголовков."""
    for name in names:
        value = request.headers.get(name)
        if value and value.upper() != "XX":
            return value.upper()[:64]
    return None


def build_request_context(request: Request) -> RequestContext:
    """Зависимость FastAPI: собирает контекст из заголовков и cookie."""
    user_agent = request.headers.get("user-agent")
    device, os_family, browser_family = _detect_device(user_agent)
    referrer = request.headers.get("referer")
    referrer_host = urlparse(referrer).hostname if referrer else None

    return RequestContext(
        locale=_detect_locale(request),
        device_type=device,
        os_family=os_family,
        browser_family=browser_family,
        country=_first_header(request, _COUNTRY_HEADERS),
        region=_first_header(request, _REGION_HEADERS),
        referrer_host=referrer_host[:160] if referrer_host else None,
        utm_source=request.query_params.get("utm_source", None),
        # Только cookie: заголовок `X-Anonymous-Id` принимался как есть, и
        # идентификатор гостя — ключ владения диалогом — назначал сам клиент.
        anonymous_id=request.cookies.get(ANONYMOUS_COOKIE),
        session_id=request.headers.get("x-session-id") or request.cookies.get("shk_sid") or "",
        ip_address=client_ip(request),
        user_agent=user_agent[:512] if user_agent else None,
    )


ContextDep = Annotated[RequestContext, Depends(build_request_context)]
