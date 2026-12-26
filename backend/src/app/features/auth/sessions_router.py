"""HTTP-эндпоинты живых сессий: список устройств и их завершение."""

from uuid import UUID

from fastapi import APIRouter, Request, Response

from app.core.deps import CurrentUserDep
from app.core.ratelimit import AuthRateLimit
from app.features.auth.cookies import clear_auth_cookies, current_session_jti, set_auth_cookies
from app.features.auth.dependencies import SessionsDep
from app.features.auth.schemas import SessionRead, TokenPair
from app.shared.context import ContextDep

router = APIRouter()


@router.get("/sessions", summary="Мои сессии")
async def list_sessions(
    request: Request,
    user: CurrentUserDep,
    sessions: SessionsDep,
) -> list[SessionRead]:
    """Устройства, с которых в аккаунт войдут прямо сейчас."""
    return await sessions.list_for_user(user.id, current_session_jti(request))


@router.delete(
    "/sessions/{session_id}",
    summary="Завершить сессию",
    dependencies=[AuthRateLimit],
)
async def revoke_session(
    *,
    session_id: UUID,
    request: Request,
    response: Response,
    user: CurrentUserDep,
    sessions: SessionsDep,
    ctx: ContextDep,
) -> TokenPair | None:
    """Завершает одну сессию; текущая при этом получает новую пару токенов."""
    pair = await sessions.revoke_one(user, session_id, current_session_jti(request), ctx)
    if pair is None:
        clear_auth_cookies(response)
        return None
    set_auth_cookies(response, pair)
    return pair


@router.post(
    "/sessions/revoke-others",
    summary="Завершить остальные сессии",
    dependencies=[AuthRateLimit],
)
async def revoke_other_sessions(
    response: Response,
    user: CurrentUserDep,
    sessions: SessionsDep,
    ctx: ContextDep,
) -> TokenPair:
    """Оставляет живой только текущую сессию."""
    pair = await sessions.revoke_others(user, ctx)
    set_auth_cookies(response, pair)
    return pair
