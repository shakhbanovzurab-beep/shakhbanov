"""Извлечение признаков читателя из запроса — вход для RecSys."""

from httpx import AsyncClient
from starlette.requests import Request

from app.shared.context import build_request_context
from app.shared.enums import DeviceType, Locale

IPHONE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
DESKTOP_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0 Safari/537.36"
)
BOT_UA = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"


def make_request(headers: dict[str, str], query: str = "") -> Request:
    """Собирает минимальный ASGI-запрос для проверки контекста."""
    raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "raw_path": b"/",
        "query_string": query.encode(),
        "headers": raw,
        "client": ("203.0.113.7", 51234),
        "scheme": "https",
        "server": ("test", 443),
    }
    return Request(scope)


def test_detects_mobile_device() -> None:
    ctx = build_request_context(make_request({"user-agent": IPHONE_UA}))

    assert ctx.device_type == DeviceType.MOBILE
    assert ctx.os_family == "iOS"


def test_detects_desktop_device() -> None:
    ctx = build_request_context(make_request({"user-agent": DESKTOP_UA}))

    assert ctx.device_type == DeviceType.DESKTOP
    assert ctx.browser_family == "Chrome"


def test_detects_bot() -> None:
    ctx = build_request_context(make_request({"user-agent": BOT_UA}))

    assert ctx.device_type == DeviceType.BOT


def test_unknown_device_without_user_agent() -> None:
    ctx = build_request_context(make_request({}))

    assert ctx.device_type == DeviceType.UNKNOWN
    assert ctx.os_family is None


def test_explicit_locale_header_wins_over_accept_language() -> None:
    ctx = build_request_context(
        make_request({"x-locale": "en", "accept-language": "ru-RU,ru;q=0.9"}),
    )

    assert ctx.locale == Locale.EN


def test_accept_language_never_chooses_the_version() -> None:
    """Язык — версия сайта, а не настройка браузера: без явного — русский."""
    assert build_request_context(make_request({"accept-language": "en-GB"})).locale == Locale.RU
    assert build_request_context(make_request({"accept-language": "ru-RU"})).locale == Locale.RU


def test_locale_defaults_to_russian() -> None:
    assert build_request_context(make_request({})).locale == Locale.RU


def test_reads_country_from_cdn_headers() -> None:
    assert build_request_context(make_request({"cf-ipcountry": "de"})).country == "DE"
    assert build_request_context(make_request({"x-vercel-ip-country": "kz"})).country == "KZ"


def test_ignores_placeholder_country() -> None:
    assert build_request_context(make_request({"cf-ipcountry": "XX"})).country is None


def test_extracts_referrer_host_only() -> None:
    ctx = build_request_context(make_request({"referer": "https://news.ycombinator.com/item?id=1"}))

    assert ctx.referrer_host == "news.ycombinator.com"


def test_takes_the_address_the_trusted_proxy_added() -> None:
    """Адрес берётся справа, на глубину доверенных прокси.

    Прокси **дописывает** к `X-Forwarded-For`, а не переписывает его: слева
    лежит ровно то, что прислал клиент. Один доверенный прокси означает, что
    настоящим является последний элемент цепочки.
    """
    ctx = build_request_context(make_request({"x-forwarded-for": "198.51.100.4, 10.0.0.1"}))

    assert ctx.ip_address == "10.0.0.1"


def test_forged_forwarded_header_does_not_win() -> None:
    """Подставленный клиентом адрес не подменяет настоящий.

    Значение из этого поля попадает в запись о согласии по 152-ФЗ, в журнал
    сессий и в проверку Turnstile. Пока читался крайний левый элемент, всё это
    подделывалось одним заголовком.
    """
    forged = build_request_context(
        make_request({"x-forwarded-for": "1.2.3.4, 203.0.113.99"}),
    )

    assert forged.ip_address == "203.0.113.99"


def test_garbage_in_the_chain_falls_back_to_the_socket() -> None:
    """Цепочка короче ожидаемой означает, что верить ей нельзя."""
    ctx = build_request_context(make_request({"x-forwarded-for": "not-an-address"}))

    assert ctx.ip_address == "203.0.113.7"


def test_falls_back_to_socket_ip() -> None:
    assert build_request_context(make_request({})).ip_address == "203.0.113.7"


def test_reads_utm_source_from_query() -> None:
    ctx = build_request_context(make_request({}, query="utm_source=telegram"))

    assert ctx.utm_source == "telegram"


def test_anonymous_id_comes_only_from_the_cookie() -> None:
    """Заголовок больше не принимается.

    Идентификатор гостя — ключ владения диалогом с агентом. Пока его можно
    было назвать заголовком, «владение» сводилось к тому, что обратившийся
    произнёс чужой идентификатор.
    """
    from_header = build_request_context(make_request({"x-anonymous-id": "abc123"}))
    from_cookie = build_request_context(make_request({"cookie": "shk_aid=cookie-id"}))

    assert from_header.anonymous_id is None
    assert from_cookie.anonymous_id == "cookie-id"


async def test_locale_flows_through_a_real_request(client: AsyncClient) -> None:
    response = await client.get("/api/v1/posts/", headers={"X-Locale": "en"})

    assert response.status_code == 200
