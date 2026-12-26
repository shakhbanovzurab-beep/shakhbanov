"""Cookie сессии, второго шага входа и похода к стороннему сервису.

Имена и параметры cookie живут здесь одним списком: их ставят, читают и гасят
ядро входа, вход через сервисы, сессии и кабинет, и второй список однажды
разошёлся бы с этим.
"""

from uuid import UUID

from fastapi import Request, Response

from app.core.config import settings
from app.core.errors import AuthenticationError
from app.core.security import MFA_CHALLENGE_TTL_SECONDS, TokenType, create_token, decode_token
from app.features.auth.schemas import TokenPair

ACCESS_COOKIE = "shk_access"
REFRESH_COOKIE = "shk_refresh"
# Cookie второго шага входа. httpOnly намеренно: challenge не нужен скрипту,
# а недоступное скрипту значение нельзя увести межсайтовым внедрением.
MFA_COOKIE = "shk_mfa"
# Cookie похода к стороннему сервису, ожидания привязки по почте и ожидания
# согласий нового читателя. Значения
# подписаны и разбираются в `oauth_state`; здесь — только имена и путь.
OAUTH_COOKIE = "shk_oauth"
OAUTH_LINK_COOKIE = "shk_oauth_link"
OAUTH_SIGNUP_COOKIE = "shk_oauth_signup"
# Все три видны только маршрутам входа через сервисы.
OAUTH_PATH = f"{settings.api_prefix}/auth/oauth"


def mfa_challenge_headers(user_id: UUID) -> dict[str, str]:
    """Заголовок, кладущий challenge второго шага в cookie.

    Заголовок, а не `response.set_cookie`: ответ здесь строит обработчик
    доменных ошибок, и cookie, поставленная на внедрённый `Response`, до
    клиента бы не доехала. `DomainError` умеет нести собственные заголовки —
    ими и пользуемся.
    """
    carrier = Response()
    carrier.set_cookie(
        MFA_COOKIE,
        create_token(user_id, TokenType.MFA_CHALLENGE),
        max_age=MFA_CHALLENGE_TTL_SECONDS,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )
    return {"set-cookie": carrier.headers["set-cookie"]}


def clear_auth_cookies(response: Response) -> None:
    """Гасит cookie сессии.

    Публичная, потому что сессия кончается не только выходом: удаление
    аккаунта в кабинете обязано погасить её так же, и переписывать имена
    cookie в чужом слайсе значило бы завести второй список, который однажды
    разойдётся с этим.
    """
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/")
    response.delete_cookie(MFA_COOKIE, path="/")
    response.delete_cookie(OAUTH_COOKIE, path=OAUTH_PATH)
    response.delete_cookie(OAUTH_LINK_COOKIE, path=OAUTH_PATH)
    response.delete_cookie(OAUTH_SIGNUP_COOKIE, path=OAUTH_PATH)


def refresh_token_of(request: Request, body: str | None = None) -> str:
    """Refresh-токен запроса: из тела, а иначе из cookie.

    Порядок именно такой. Тело нужно мобильному и серверному клиенту, у
    которых cookie нет; cookie — браузеру, который к httpOnly-значению не
    имеет доступа из скрипта. Без второй ветви обновление сессии в браузере
    было невозможно вовсе.
    """
    token = body or request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise AuthenticationError("Сессия недействительна", code="refresh_missing")
    return token


def current_session_jti(request: Request) -> str | None:
    """Идентификатор сессии, из которой пришёл запрос.

    Нужен вкладке «Безопасность»: без него нельзя ни отметить текущее
    устройство в списке, ни отличить «завершить чужую сессию» от «выйти».
    Подпись здесь проверяется, а истёкший срок — нет: сессия, чей refresh
    просрочен, всё равно не найдётся среди живых.
    """
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        return None
    try:
        payload = decode_token(raw, TokenType.REFRESH)
    except AuthenticationError:
        return None
    jti: str | None = payload.get("jti")
    return jti


def set_auth_cookies(response: Response, pair: TokenPair) -> None:
    """Кладёт токены в httpOnly-cookie: SSR Next.js читает их на сервере."""
    secure = settings.is_production
    response.set_cookie(
        ACCESS_COOKIE,
        pair.access_token,
        max_age=settings.access_token_ttl_seconds,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        pair.refresh_token,
        max_age=settings.refresh_token_ttl_seconds,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
