"""Второй фактор входа и вход через сторонние сервисы.

Проверяются обещания, а не вызовы: «второй фактор нельзя обойти другим
способом входа», «подсмотренный код не работает дважды», «резервный код
одноразовый», «последний способ войти нельзя отключить», «чужой профиль
провайдера не открывает чужой аккаунт».
"""

from datetime import UTC, datetime

import pyotp
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.auth.two_factor import STEP_SECONDS, TwoFactorService
from app.models import User, UserSettings
from app.shared.context import RequestContext
from app.shared.enums import DeviceType, Locale, UserRole

API = "/api/v1"
AUTH = f"{API}/auth"
PASSWORD = "Очень-Надёжный-Пароль-7"


def context() -> RequestContext:
    """Пустой контекст запроса для вызовов сервиса напрямую."""
    return RequestContext(
        locale=Locale.RU,
        device_type=DeviceType.DESKTOP,
        os_family=None,
        browser_family=None,
        country=None,
        region=None,
        referrer_host=None,
        utm_source=None,
        anonymous_id=None,
        session_id="",
        ip_address=None,
        user_agent=None,
    )


@pytest.fixture
async def member(session: AsyncSession) -> User:
    """Читатель с паролем и подтверждённой почтой."""
    from app.core.security import hash_password  # noqa: PLC0415

    user = User(
        email="member@shakhbanov.org",
        display_name="Участник",
        slug="member",
        role=UserRole.READER,
        password_hash=await hash_password(PASSWORD),
        email_verified_at=datetime.now(UTC),
    )
    user.settings = UserSettings()
    session.add(user)
    await session.commit()
    return user


async def enable_totp(session: AsyncSession, user: User) -> str:
    """Включает второй фактор и возвращает секрет TOTP."""
    guard = TwoFactorService(session)
    secret, _ = await guard.begin_setup(user)
    await guard.enable(user, pyotp.TOTP(secret, interval=STEP_SECONDS).now())
    return secret
