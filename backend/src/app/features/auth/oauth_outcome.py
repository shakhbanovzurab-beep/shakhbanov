"""Чем кончился вход через сервис: сессия, согласия или код из письма.

Один разбор на два способа вернуться от провайдера — переходом на адрес
возврата и ответом фирменного виджета на странице. Второй разбор однажды
разошёлся бы с первым, и один из путей стал бы, например, заводить аккаунт
без согласий.

Второй фактор отсюда не ловится: отказ `TwoFactorRequiredError` летит к
вызывающему, потому что переход и JSON превращают его в шаг кода по-разному.
"""

from typing import Annotated

from fastapi import Path, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AuthenticationError
from app.features.auth.cookies import set_auth_cookies
from app.features.auth.jobs import schedule_avatar
from app.features.auth.oauth import ExternalProfile
from app.features.auth.oauth_providers import title_of
from app.features.auth.oauth_service import LinkRequired, OAuthService, SignupRequired
from app.features.auth.oauth_state import (
    OAuthFlow,
    PendingLink,
    set_link_cookie,
    set_signup_cookie,
)
from app.features.auth.schemas import OAuthResult
from app.features.auth.service.notices import notify_security
from app.features.auth.sessions import SessionService
from app.features.users.models import User
from app.shared.context import RequestContext

OAuthProviderPath = Annotated[
    str,
    Path(pattern=r"^[a-z]{2,32}$", description="Ключ провайдера"),
]


async def resolve(
    response: Response,
    *,
    session: AsyncSession,
    sessions: SessionService,
    ctx: RequestContext,
    profile: ExternalProfile,
) -> OAuthResult:
    """Открывает сессию по профилю или ставит читателя на следующий шаг."""
    accounts = OAuthService(session)
    try:
        user = await accounts.sign_in(profile)
    except SignupRequired as pending:
        set_signup_cookie(response, pending.profile)
        return OAuthResult(status="consent", provider=profile.provider)
    except LinkRequired as pending:
        await wait_for_code(response, accounts, pending.user, profile)
        return OAuthResult(status="link", provider=profile.provider)
    await schedule_avatar(user, profile.avatar_url)
    set_auth_cookies(response, await sessions.open_for(user, ctx))
    return OAuthResult(status="signed_in", provider=profile.provider)


async def wait_for_code(
    response: Response,
    accounts: OAuthService,
    user: User,
    profile: ExternalProfile,
) -> None:
    """Шлёт код на почту аккаунта, а профиль кладёт ждать его в этот браузер."""
    await accounts.offer_link(user, profile.provider)
    set_link_cookie(
        response,
        PendingLink(
            user_id=user.id,
            provider=profile.provider,
            subject=profile.subject,
            email=profile.email,
        ),
    )


async def link_viewer(
    session: AsyncSession,
    viewer: User | None,
    flow: OAuthFlow,
    profile: ExternalProfile,
) -> None:
    """Подключает сервис к аккаунту, из которого начали поход.

    Подключает тот, кто начинал: сменившийся за время похода вошедший чужой
    профиль себе не получит.
    """
    if viewer is None or viewer.id != flow.user_id:
        raise AuthenticationError("Сессия истекла — войдите заново", code="oauth_no_session")
    await OAuthService(session).link(viewer, profile)
    await schedule_avatar(viewer, profile.avatar_url)
    await notify_security(session, viewer, f"Подключён вход через {title_of(profile.provider)}")
