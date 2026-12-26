"""Кабинет: общие адреса и читатели, на которых проверяются обещания.

До этих проверок кабинет не проверялся ничем. Они сгруппированы не
по эндпоинтам, а по обещаниям, которые кабинет даёт читателю: «моё видно
только мне», «правка не затирает чужую», «критическое действие требует
подтверждения», «настройка что-то делает».
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User, UserSettings
from app.shared.enums import UserRole

API = "/api/v1"
ME = f"{API}/me"


@pytest.fixture
async def reader(session: AsyncSession) -> User:
    """Обычный читатель с подтверждённой почтой и настройками по умолчанию."""
    user = User(
        email="reader@shakhbanov.org",
        display_name="Читатель",
        slug="reader",
        role=UserRole.READER,
        email_verified_at=datetime.now(UTC),
    )
    user.settings = UserSettings()
    session.add(user)
    await session.commit()
    return user


@pytest.fixture
async def stranger(session: AsyncSession) -> User:
    """Посторонний: на его данных проверяется изоляция."""
    user = User(
        email="stranger@shakhbanov.org",
        display_name="Посторонний",
        slug="stranger",
        role=UserRole.READER,
        email_verified_at=datetime.now(UTC),
    )
    user.settings = UserSettings()
    session.add(user)
    await session.commit()
    return user
