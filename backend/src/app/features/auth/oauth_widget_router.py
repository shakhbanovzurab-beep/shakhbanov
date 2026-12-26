"""HTTP-эндпоинты фирменных кнопок входа и следующих за ними шагов.

Фирменная кнопка провайдера открывает его окно сама и отдаёт результат
странице, а не переходом на наш адрес возврата:

- VK ID One Tap — код авторизации и `device_id`. `state` и отпечаток PKCE
  кнопка получила от `/oauth/vk/start`, а `code_verifier` лежит в cookie
  похода: код по-прежнему обменивает сервер, и `state` сверяется так же,
  как на переходе.
- Яндекс ID (мгновенная авторизация) — сразу access-токен. Профиль по нему
  читается, только если провайдер подтверждает, что токен выдан нашему
  приложению (`oauth.profile_from_token`).

Ответ — JSON с исходом (`OAuthResult`), второй фактор — тот же отказ
`mfa_required` с challenge в cookie, что у входа по коду: форма уже умеет
его разбирать.
"""

from fastapi import APIRouter, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import OptionalUserDep, SessionDep
from app.core.errors import NotFoundError, TwoFactorRequiredError
from app.core.ratelimit import AuthRateLimit
from app.features.auth import oauth, oauth_providers
from app.features.auth.cookies import mfa_challenge_headers, set_auth_cookies
from app.features.auth.dependencies import SessionsDep
from app.features.auth.jobs import schedule_avatar
from app.features.auth.oauth import ExternalProfile
from app.features.auth.oauth_outcome import OAuthProviderPath, link_viewer, resolve, wait_for_code
from app.features.auth.oauth_service import LinkRequired, OAuthService
from app.features.auth.oauth_signup import OAuthSignup
from app.features.auth.oauth_state import (
    Intent,
    consume_flow_cookie,
    drop_link_cookie,
    drop_signup_cookie,
    read_link_cookie,
    read_signup_cookie,
)
from app.features.auth.schemas import (
    OAuthCode,
    OAuthLinkConfirm,
    OAuthResult,
    OAuthSignupConsent,
    OAuthToken,
    TokenPair,
)
from app.features.auth.service.notices import announce_new_user, notify_security
from app.features.auth.sessions import SessionService
from app.shared.context import ContextDep, RequestContext

router = APIRouter()


async def _finish(
    response: Response,
    *,
    session: AsyncSession,
    sessions: SessionService,
    ctx: RequestContext,
    profile: ExternalProfile,
) -> OAuthResult:
    """Исход входа; второй фактор — шаг кода с challenge в cookie."""
    try:
        return await resolve(response, session=session, sessions=sessions, ctx=ctx, profile=profile)
    except TwoFactorRequiredError as challenge:
        challenge.headers.update(mfa_challenge_headers(challenge.user_id))
        raise


@router.post(
    "/oauth/{provider}/code",
    summary="Вход по коду от фирменной кнопки",
    dependencies=[AuthRateLimit],
)
async def oauth_code(  # noqa: PLR0917 — все параметры суть зависимости FastAPI
    provider: OAuthProviderPath,
    payload: OAuthCode,
    request: Request,
    response: Response,
    session: SessionDep,
    sessions: SessionsDep,
    viewer: OptionalUserDep,
    ctx: ContextDep,
) -> OAuthResult:
    """Меняет код от VK ID One Tap на сессию — с `state` и PKCE похода."""
    known = oauth_providers.require(provider)
    flow = consume_flow_cookie(request, response, provider, payload.state)
    profile = await oauth.exchange(
        known,
        oauth.Grant(
            code=payload.code,
            state=flow.state,
            code_verifier=flow.code_verifier,
            device_id=payload.device_id,
        ),
    )
    if flow.intent is Intent.LINK:
        await link_viewer(session, viewer, flow, profile)
        return OAuthResult(status="signed_in", provider=provider)
    return await _finish(response, session=session, sessions=sessions, ctx=ctx, profile=profile)


@router.post(
    "/oauth/{provider}/token",
    summary="Вход по токену от фирменной кнопки",
    dependencies=[AuthRateLimit],
)
async def oauth_token(  # noqa: PLR0917 — все параметры суть зависимости FastAPI
    provider: OAuthProviderPath,
    payload: OAuthToken,
    response: Response,
    session: SessionDep,
    sessions: SessionsDep,
    ctx: ContextDep,
) -> OAuthResult:
    """Меняет access-токен от кнопки Яндекс ID на сессию."""
    known = oauth_providers.require(provider)
    if known.owner_field is None:
        raise NotFoundError("Такой способ входа не подключён", code="oauth_provider_unknown")
    profile = await oauth.profile_from_token(known, payload.access_token)
    return await _finish(response, session=session, sessions=sessions, ctx=ctx, profile=profile)


@router.post(
    "/oauth/signup",
    summary="Согласия нового читателя, вошедшего через сервис",
    dependencies=[AuthRateLimit],
)
async def oauth_signup(  # noqa: PLR0917 — все параметры суть зависимости FastAPI
    payload: OAuthSignupConsent,
    request: Request,
    response: Response,
    session: SessionDep,
    sessions: SessionsDep,
    ctx: ContextDep,
) -> OAuthResult:
    """Заводит аккаунт после галочек согласий и открывает сессию.

    Профиль берётся из подписанной cookie, которую поставил вход через
    сервис; без неё ручка ничего не заводит.
    """
    profile = read_signup_cookie(request)
    signup = OAuthSignup(session)
    try:
        user = await signup.register(profile, ctx, marketing_consent=payload.marketing_consent)
    except LinkRequired as pending:
        drop_signup_cookie(response)
        await wait_for_code(response, OAuthService(session), pending.user, profile)
        return OAuthResult(status="link", provider=profile.provider)
    drop_signup_cookie(response)
    await schedule_avatar(user, profile.avatar_url)
    set_auth_cookies(response, await sessions.open_for(user, ctx))
    await announce_new_user(user)
    return OAuthResult(status="signed_in", provider=profile.provider, registered=True)


@router.post(
    "/oauth/link/confirm",
    summary="Подтвердить подключение сервиса кодом из письма",
    dependencies=[AuthRateLimit],
)
async def confirm_oauth_link(  # noqa: PLR0917 — все параметры суть зависимости FastAPI
    payload: OAuthLinkConfirm,
    request: Request,
    response: Response,
    session: SessionDep,
    sessions: SessionsDep,
    ctx: ContextDep,
) -> TokenPair:
    """Привязывает профиль сервиса к аккаунту с той же почтой и открывает сессию.

    Профиль берётся из подписанной cookie браузера, начавшего вход, код — из
    письма на почту аккаунта. Неверный код cookie не гасит: читатель
    исправляет опечатку, а не начинает заново; перебор останавливает счётчик
    попыток самого кода.
    """
    pending = read_link_cookie(request)
    user, registered = await OAuthService(session).confirm_link(pending, payload.code)
    drop_link_cookie(response)
    await notify_security(
        session,
        user,
        f"Подключён вход через {oauth_providers.title_of(pending.provider)}",
    )
    try:
        pair = await sessions.open_for(user, ctx)
    except TwoFactorRequiredError as challenge:  # pragma: no cover — 2FA исключён при привязке
        challenge.headers.update(mfa_challenge_headers(challenge.user_id))
        raise
    if registered:
        await announce_new_user(user)
    set_auth_cookies(response, pair)
    return pair.model_copy(update={"registered": registered})
