"""Заведение администратора из переменных окружения."""

import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bootstrap_admin import MIN_PASSWORD_LENGTH, bootstrap
from app.core.config import settings
from app.core.security import verify_password
from app.models import User
from app.shared.enums import UserRole

STRONG_PASSWORD = "очень-длинный-и-надёжный-пароль"


@pytest.fixture
def admin_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Задаёт креды администратора в настройках."""
    monkeypatch.setattr(settings, "admin_email", "Admin@Example.COM")
    monkeypatch.setattr(settings, "admin_password", SecretStr(STRONG_PASSWORD))


async def test_bootstrap_creates_admin(
    session: AsyncSession,
    admin_env: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.bootstrap_admin.session_factory", lambda: _Ctx(session))

    assert await bootstrap() == 0

    user = await session.scalar(select(User).where(User.email == "admin@example.com"))
    assert user is not None
    assert user.role == UserRole.ADMIN
    assert user.password_hash is not None
    assert verify_password(STRONG_PASSWORD, user.password_hash)


async def test_bootstrap_promotes_existing_account(
    session: AsyncSession,
    admin_env: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session.add(User(email="admin@example.com", display_name="Читатель", slug="reader"))
    await session.commit()
    monkeypatch.setattr("app.bootstrap_admin.session_factory", lambda: _Ctx(session))

    assert await bootstrap() == 0

    user = await session.scalar(select(User).where(User.email == "admin@example.com"))
    assert user is not None
    assert user.role == UserRole.ADMIN


async def test_bootstrap_refuses_without_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "admin_email", None)
    monkeypatch.setattr(settings, "admin_password", None)

    assert await bootstrap() == 1


async def test_bootstrap_refuses_short_password(monkeypatch: pytest.MonkeyPatch) -> None:
    """Секретный путь не спасает от слабого пароля — он его не заменяет."""
    monkeypatch.setattr(settings, "admin_email", "admin@example.com")
    monkeypatch.setattr(settings, "admin_password", SecretStr("a" * (MIN_PASSWORD_LENGTH - 1)))

    assert await bootstrap() == 1


class _Ctx:
    """Отдаёт готовую сессию теста вместо создания новой."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def __aenter__(self) -> AsyncSession:
        return self._session

    async def __aexit__(self, *_: object) -> None:
        return None
