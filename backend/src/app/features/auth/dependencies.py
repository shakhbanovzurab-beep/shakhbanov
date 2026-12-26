"""Зависимости эндпоинтов аутентификации: сервисы на сессии запроса."""

from typing import Annotated

from fastapi import Depends

from app.core.deps import SessionDep
from app.features.auth.service import AuthService
from app.features.auth.sessions import SessionService
from app.features.auth.two_factor import TwoFactorService


def get_service(session: SessionDep) -> AuthService:
    """Зависимость: сервис аутентификации на сессии запроса."""
    return AuthService(session)


ServiceDep = Annotated[AuthService, Depends(get_service)]


def get_sessions(session: SessionDep) -> SessionService:
    """Зависимость: сервис живых сессий на сессии запроса."""
    return SessionService(session, AuthService(session))


SessionsDep = Annotated[SessionService, Depends(get_sessions)]


def get_guard(session: SessionDep) -> TwoFactorService:
    """Зависимость: сервис второго фактора на сессии запроса."""
    return TwoFactorService(session)


GuardDep = Annotated[TwoFactorService, Depends(get_guard)]
