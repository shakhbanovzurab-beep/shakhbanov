"""HTTP-эндпоинты аутентификации.

Здесь ядро входа: регистрация, вход паролем и кодом, второй шаг, обновление
пары и выход. Вход через сервисы, настройка второго фактора и живые сессии —
своими модулями; их маршруты подключаются в конец этого роутера в том же
порядке, в каком стояли, и получают его префикс и теги.
"""

from collections.abc import Awaitable

from fastapi import APIRouter, Request, Response, status

from app.core.deps import CurrentUserDep
from app.core.errors import AuthenticationError, TwoFactorRequiredError
from app.core.ratelimit import AuthRateLimit
from app.features.auth import oauth_router, sessions_router, two_factor_router
from app.features.auth.cookies import (
    MFA_COOKIE,
    OAUTH_COOKIE,
    OAUTH_PATH,
    REFRESH_COOKIE,
    clear_auth_cookies,
    mfa_challenge_headers,
    refresh_token_of,
    set_auth_cookies,
)
from app.features.auth.dependencies import ServiceDep, SessionsDep
from app.features.auth.schemas import (
    CodeConsume,
    EmailStart,
    LoginCodeRequest,
    LoginRequest,
    PasswordChange,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    TwoFactorCode,
)
from app.shared import turnstile
from app.shared.context import ContextDep

router = APIRouter(prefix="/auth", tags=["auth"])


async def sign_in(response: Response, issuing: Awaitable[TokenPair]) -> TokenPair:
    """Завершает вход: кладёт пару в cookie или разворачивает второй шаг.

    Обёртка одна на три способа входа — пароль, код из письма, ссылка из
    письма. Второй фактор обязан действовать на все три: иначе он обходится
    нажатием «войти по коду», а почта у угонщика, как правило, уже есть, и
    защита существует только на бумаге.
    """
    try:
        pair = await issuing
    except TwoFactorRequiredError as challenge:
        challenge.headers.update(mfa_challenge_headers(challenge.user_id))
        raise
    set_auth_cookies(response, pair)
    return pair


@router.post(
    "/register",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Регистрация",
    dependencies=[AuthRateLimit],
)
async def register(
    payload: RegisterRequest,
    service: ServiceDep,
    ctx: ContextDep,
) -> dict[str, str]:
    """Заводит аккаунт и отправляет письмо с подтверждением.

    Входа здесь нет: пока почта не подтверждена ссылкой или кодом из письма,
    аккаунт не считается зарегистрированным и токены не выдаются.
    """
    await turnstile.verify(
        payload.captcha_token,
        action=turnstile.ACTION_AUTH,
        remote_ip=ctx.ip_address,
    )
    await service.register(
        payload.email,
        payload.password,
        payload.display_name,
        ctx,
        marketing_consent=payload.marketing_consent,
    )
    return {"status": "verify_email"}


@router.post(
    "/email",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Вход или регистрация по почте",
    dependencies=[AuthRateLimit],
)
async def start_with_email(
    payload: EmailStart,
    service: ServiceDep,
    ctx: ContextDep,
) -> dict[str, str]:
    """Отправляет код: вход для знакомого адреса, регистрацию для нового.

    Ответ одинаков независимо от того, есть ли аккаунт: иначе эндпоинт
    превращается в способ перебирать зарегистрированные адреса. Код
    обменивается на вход в `/auth/code`.
    """
    await turnstile.verify(
        payload.captcha_token,
        action=turnstile.ACTION_AUTH,
        remote_ip=ctx.ip_address,
    )
    await service.start_with_email(
        payload.email,
        ctx,
        marketing_consent=payload.marketing_consent,
    )
    return {"status": "sent"}


@router.post("/login", summary="Вход по паролю", dependencies=[AuthRateLimit])
async def login(
    payload: LoginRequest,
    response: Response,
    service: ServiceDep,
    ctx: ContextDep,
) -> TokenPair:
    """Проверяет учётные данные и выдаёт пару токенов."""
    await turnstile.verify(
        payload.captcha_token,
        action=turnstile.ACTION_AUTH,
        remote_ip=ctx.ip_address,
    )
    return await sign_in(response, service.login(payload.email, payload.password, ctx))


@router.post(
    "/login-code",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Код на почту",
    dependencies=[AuthRateLimit],
)
async def request_login_code(
    payload: LoginCodeRequest,
    service: ServiceDep,
    ctx: ContextDep,
) -> dict[str, str]:
    """Отправляет одноразовый код входа.

    Ответ одинаков независимо от того, есть ли такой аккаунт: иначе эндпоинт
    превращается в способ перебирать зарегистрированные адреса.
    """
    await turnstile.verify(
        payload.captcha_token,
        action=turnstile.ACTION_AUTH,
        remote_ip=ctx.ip_address,
    )
    await service.send_login_code(payload.email)
    return {"status": "sent"}


@router.post("/code", summary="Вход по коду из письма", dependencies=[AuthRateLimit])
async def consume_code(
    payload: CodeConsume,
    response: Response,
    service: ServiceDep,
    ctx: ContextDep,
) -> TokenPair:
    """Обменивает код из письма на пару токенов и подтверждает адрес."""
    return await sign_in(response, service.consume_code(payload.email, payload.code, ctx))


@router.post("/2fa", summary="Второй шаг входа", dependencies=[AuthRateLimit])
async def complete_two_factor(
    payload: TwoFactorCode,
    request: Request,
    response: Response,
    sessions: SessionsDep,
    ctx: ContextDep,
) -> TokenPair:
    """Обменивает код второго фактора на пару токенов доступа.

    Challenge берётся из cookie, а не из тела: он не нужен скрипту, и
    недоступное скрипту значение нельзя увести межсайтовым внедрением. Пароль
    здесь не спрашивается снова — он проверен на первом шаге, а хранить его в
    браузере ради второго запроса было бы хуже любой защиты, которую даёт
    второй фактор.
    """
    challenge = request.cookies.get(MFA_COOKIE)
    if not challenge:
        raise AuthenticationError("Начните вход заново", code="mfa_challenge_missing")
    pair = await sessions.complete_two_factor(challenge, payload.code, ctx)
    response.delete_cookie(MFA_COOKIE, path="/")
    response.delete_cookie(OAUTH_COOKIE, path=OAUTH_PATH)
    set_auth_cookies(response, pair)
    return pair


@router.post("/refresh", summary="Обновление токенов", dependencies=[AuthRateLimit])
async def refresh(
    request: Request,
    response: Response,
    service: ServiceDep,
    ctx: ContextDep,
    payload: RefreshRequest | None = None,
) -> TokenPair:
    """Ротация refresh-токена: прежний отзывается."""
    token = refresh_token_of(request, payload.refresh_token if payload else None)
    pair = await service.refresh(token, ctx)
    set_auth_cookies(response, pair)
    return pair


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Выход")
async def logout(
    request: Request,
    response: Response,
    service: ServiceDep,
    payload: RefreshRequest | None = None,
) -> None:
    """Отзывает текущую сессию и чистит cookie.

    Cookie гасятся всегда, даже когда токена не нашлось: выход обязан
    заканчиваться выходом, а не отказом. Прежде кабинет «выходил» ссылкой на
    форму входа — то есть не выходил вовсе, и на чужом компьютере сессия
    оставалась жить.
    """
    token = payload.refresh_token if payload else None
    await service.logout(token or request.cookies.get(REFRESH_COOKIE) or "")
    clear_auth_cookies(response)


@router.post(
    "/logout-everywhere",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Выход на всех устройствах",
    dependencies=[AuthRateLimit],
)
async def logout_everywhere(user: CurrentUserDep, response: Response, service: ServiceDep) -> None:
    """Отзывает все активные сессии пользователя."""
    await service.logout_everywhere(user.id)
    clear_auth_cookies(response)


@router.post("/password", summary="Смена пароля", dependencies=[AuthRateLimit])
async def change_password(
    payload: PasswordChange,
    user: CurrentUserDep,
    response: Response,
    service: ServiceDep,
    ctx: ContextDep,
) -> TokenPair:
    """Меняет пароль, обрывает остальные сессии и продлевает текущую."""
    pair = await service.change_password(
        user,
        payload.current_password,
        payload.new_password,
        ctx,
    )
    set_auth_cookies(response, pair)
    return pair


# Порядок подключения — прежний порядок объявления: сначала вход через
# сервисы, затем второй фактор, затем сессии.
router.include_router(oauth_router.router)
router.include_router(two_factor_router.router)
router.include_router(sessions_router.router)
