"""HTTP-эндпоинты входа через сторонние сервисы: переход к провайдеру и обратно.

Переходом пользуются кабинет (подключение сервиса к аккаунту) и форма входа,
когда фирменная кнопка провайдера не загрузилась. Сами фирменные кнопки
обходятся без перехода — их ручки в `oauth_widget_router`. Маршруты
подключаются к роутеру аутентификации и получают его префикс и теги.
"""

from typing import Annotated

import httpx
from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import RedirectResponse

from app.core.config import settings
from app.core.deps import CurrentUserDep, OptionalUserDep, SessionDep
from app.core.errors import AuthenticationError, DomainError, TwoFactorRequiredError
from app.core.logging import get_logger
from app.core.ratelimit import AuthRateLimit
from app.features.auth import oauth, oauth_providers, oauth_widget_router
from app.features.auth.cookies import mfa_challenge_headers
from app.features.auth.dependencies import SessionsDep
from app.features.auth.oauth_outcome import OAuthProviderPath, link_viewer, resolve
from app.features.auth.oauth_service import OAuthService
from app.features.auth.oauth_state import (
    Intent,
    OAuthFlow,
    consume_flow_cookie,
    drop_flow_cookie,
    set_flow_cookie,
)
from app.features.auth.schemas import OAuthCallback, OAuthLink, OAuthProvider, OAuthStart
from app.features.auth.service.notices import notify_security
from app.shared.context import ContextDep

log = get_logger(__name__)

router = APIRouter()

# Куда возвращается читатель, если адреса возврата нет: подключение сервиса
# начинается из кабинета, и туда же оно приводит.
_ACCOUNT_PATH = "/account?tab=security"


def _auth_page(**params: str | None) -> str:
    """Адрес формы входа с шагом или кодом отказа."""
    query = httpx.QueryParams({key: value for key, value in params.items() if value})
    return f"{settings.site_url}/auth?{query}"


@router.get("/oauth", summary="Способы входа через сервисы")
async def oauth_providers_list() -> list[OAuthProvider]:
    """Провайдеры, у которых есть учётные данные.

    Список пуст, пока не заданы настройки: кнопка входа, ведущая в отказ, хуже
    отсутствующей.
    """
    providers = []
    for item in oauth_providers.enabled():
        credentials = item.credentials()
        if credentials is not None:
            providers.append(
                OAuthProvider(key=item.key, title=item.title, client_id=credentials[0]),
            )
    return providers


@router.post(
    "/oauth/{provider}/start",
    summary="Начать вход через сервис",
    dependencies=[AuthRateLimit],
)
async def start_oauth(
    provider: OAuthProviderPath,
    response: Response,
    viewer: OptionalUserDep,
    next_path: Annotated[str | None, Query(alias="next", max_length=512)] = None,
) -> OAuthStart:
    """Выдаёт адрес провайдера и кладёт поход в подписанную cookie.

    Вошедший читатель подключает сервис к своему аккаунту, гость — входит.
    Различие фиксируется здесь же, в намерении, а не выводится потом из
    наличия сессии: сессия за время похода к провайдеру может истечь.

    `next` — страница, на которую читатель вернётся после входа. Принимается
    только путь на этом сайте; всё остальное молча отбрасывается.
    """
    known = oauth_providers.require(provider)
    flow = OAuthFlow.begin(provider, viewer.id if viewer is not None else None, next_path)
    set_flow_cookie(response, flow)
    challenge = flow.code_challenge()
    return OAuthStart(
        url=oauth_providers.authorize_url(known, flow.state, challenge),
        state=flow.state,
        code_challenge=challenge,
        redirect_uri=oauth_providers.redirect_uri(known),
    )


@router.get(
    "/oauth/{provider}/callback",
    summary="Возврат от сервиса",
    dependencies=[AuthRateLimit],
    response_class=RedirectResponse,
    status_code=status.HTTP_303_SEE_OTHER,
    include_in_schema=False,
)
async def finish_oauth(  # noqa: PLR0917 — все параметры суть зависимости FastAPI
    provider: OAuthProviderPath,
    request: Request,
    session: SessionDep,
    sessions: SessionsDep,
    viewer: OptionalUserDep,
    ctx: ContextDep,
    returned: Annotated[OAuthCallback, Query()],
) -> RedirectResponse:
    """Меняет код авторизации на сессию и возвращает читателя на сайт.

    Сюда приходит человек в браузере, поэтому любой исход — переход, а не
    JSON. Отказ провайдера обычен: читатель мог нажать «отмена», и показывать
    ему страницу ошибки API за это неправильно. Текст ошибки провайдера
    наружу не попадает — форма входа получает только наш код.
    """
    # Адрес переписывается у этого же ответа, а не заводится новый: в нём уже
    # стоит гашение cookie похода, и потерять его на ветке отказа значило бы
    # оставить метку от неудавшейся попытки.
    response = RedirectResponse(
        f"{settings.site_url}{_ACCOUNT_PATH}",
        status_code=status.HTTP_303_SEE_OTHER,
    )
    next_path: str | None = None
    try:
        known = oauth_providers.require(provider)
        _refuse_on_provider_error(response, provider, returned)
        flow = consume_flow_cookie(request, response, provider, returned.state)
        next_path = flow.next_path
        if not returned.code:
            raise AuthenticationError("Сервис не вернул код", code="oauth_no_code")
        profile = await oauth.exchange(
            known,
            oauth.Grant(
                code=returned.code,
                state=flow.state,
                code_verifier=flow.code_verifier,
                device_id=returned.device_id,
            ),
        )
        if flow.intent is Intent.LINK:
            await link_viewer(session, viewer, flow, profile)
            return response
        result = await resolve(
            response, session=session, sessions=sessions, ctx=ctx, profile=profile
        )
    except TwoFactorRequiredError as challenge:
        # Первый шаг пройден у провайдера, второй — на форме входа: challenge
        # ложится в cookie, и форма сразу открывается на поле кода.
        mfa_cookie = mfa_challenge_headers(challenge.user_id)["set-cookie"]
        response.headers.append("set-cookie", mfa_cookie)
        response.headers["location"] = _auth_page(step="mfa", next=next_path)
        return response
    except DomainError as failure:
        log.info("oauth_failed", provider=provider, code=failure.code)
        response.headers["location"] = _auth_page(error=failure.code, next=next_path)
        return response

    if result.status == "signed_in":
        response.headers["location"] = f"{settings.site_url}{next_path or _ACCOUNT_PATH}"
    else:
        response.headers["location"] = _auth_page(
            step=result.status,
            provider=provider,
            next=next_path,
        )
    return response


def _refuse_on_provider_error(
    response: Response,
    provider: str,
    returned: OAuthCallback,
) -> None:
    """Отказ провайдера — наш код отказа; его текст наружу не идёт."""
    if returned.error is None:
        return
    drop_flow_cookie(response)
    log.info("oauth_refused", provider=provider, error=returned.error[:64])
    raise AuthenticationError(
        "Вход не состоялся",
        code="oauth_cancelled" if returned.error == "access_denied" else "oauth_provider_error",
    )


@router.delete(
    "/oauth/{provider}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Отключить сервис",
    dependencies=[AuthRateLimit],
)
async def unlink_oauth(
    provider: OAuthProviderPath,
    session: SessionDep,
    user: CurrentUserDep,
) -> None:
    """Отключает провайдера. Последний способ входа отключить нельзя."""
    await OAuthService(session).unlink(user, provider)
    await notify_security(
        session,
        user,
        f"Отключён вход через {oauth_providers.title_of(provider)}",
    )


@router.get("/oauth/linked", summary="Подключённые сервисы")
async def linked_oauth(session: SessionDep, user: CurrentUserDep) -> list[OAuthLink]:
    """Что подключено к аккаунту сейчас."""
    return [
        OAuthLink(
            provider=row.provider,
            title=oauth_providers.title_of(row.provider),
            email=row.email,
            linked_at=row.created_at,
        )
        for row in await OAuthService(session).linked(user.id)
    ]


router.include_router(oauth_widget_router.router)
