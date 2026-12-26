"""Общие зависимости: сессия БД, текущий пользователь, проверка ролей."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import get_redis
from app.core.db import get_session
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.security import TOKEN_VERSION_CLAIM, TokenType, decode_token
from app.features.users.models import User
from app.shared.enums import UserRole

SessionDep = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]

_BEARER = "bearer"


def _extract_token(request: Request) -> str | None:
    """Достаёт access-токен из заголовка Authorization или cookie."""
    header = request.headers.get("authorization")
    if header:
        scheme, _, value = header.partition(" ")
        if scheme.lower() == _BEARER and value:
            return value.strip()
    return request.cookies.get("shk_access")


async def get_current_user_optional(request: Request, session: SessionDep) -> User | None:
    """Возвращает пользователя, если запрос аутентифицирован, иначе None.

    Публичные страницы работают и для гостей, поэтому отсутствие токена — не ошибка.
    """
    token = _extract_token(request)
    if not token:
        return None
    try:
        payload = decode_token(token, TokenType.ACCESS)
    except AuthenticationError:
        return None
    user = await session.get(User, UUID(payload["sub"]))
    if user is None or not user.is_active:
        return None
    # Версия сессий сверяется на каждом запросе. Смена пароля и выход со всех
    # устройств увеличивают счётчик, и все ранее выданные access-токены
    # перестают действовать сразу, а не через четверть часа.
    if payload.get(TOKEN_VERSION_CLAIM) != user.token_version:
        return None
    return user


async def get_current_user(
    user: Annotated[User | None, Depends(get_current_user_optional)],
) -> User:
    """Требует аутентификации."""
    if user is None:
        raise AuthenticationError("Требуется вход в аккаунт")
    return user


async def get_staff_user(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Требует прав автора или администратора."""
    if not user.is_staff:
        raise PermissionDeniedError("Раздел доступен только редакции")
    return user


async def get_editor_user(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Требует прав редактора: публикация и модерация чужого материала.

    Автор пишет своё, редактор отвечает за выпуск. Разделение появилось потому,
    что до него обе роли были одной: любой автор мог переписать, снять с
    публикации или переадресовать чужую статью, а заодно видел очередь
    модерации всего сайта и расход на модель в долларах.
    """
    if not user.is_editor:
        raise PermissionDeniedError("Действие доступно редактору или администратору")
    return user


async def get_admin_user(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Требует прав администратора."""
    if user.role != UserRole.ADMIN:
        raise PermissionDeniedError("Действие доступно только администратору")
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]
OptionalUserDep = Annotated[User | None, Depends(get_current_user_optional)]
StaffUserDep = Annotated[User, Depends(get_staff_user)]
EditorUserDep = Annotated[User, Depends(get_editor_user)]
AdminUserDep = Annotated[User, Depends(get_admin_user)]
