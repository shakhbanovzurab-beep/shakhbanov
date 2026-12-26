"""Исходные записи тестов: автор, редактор, администратор, раздел и серия.

Подключаются плагином из корневого `conftest.py` и видны всем тестам так же,
как прежде, когда жили в нём самом: это данные, а не оснастка базы и клиента.
"""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category, Series, User, UserSettings
from app.shared.enums import UserRole


@pytest.fixture
async def author(session: AsyncSession) -> User:
    """Автор, от чьего имени публикуются материалы."""
    user = User(
        email="zurab@shakhbanov.org",
        display_name="Зураб Шахбанов",
        slug="zurab",
        role=UserRole.AUTHOR,
        bio="Data scientist",
    )
    user.settings = UserSettings()
    session.add(user)
    await session.commit()
    return user


@pytest.fixture
async def editor(session: AsyncSession) -> User:
    """Редактор: выпускает и модерирует чужой материал."""
    user = User(
        email="editor@shakhbanov.org",
        display_name="Редактор",
        slug="editor",
        role=UserRole.EDITOR,
    )
    user.settings = UserSettings()
    session.add(user)
    await session.commit()
    return user


@pytest.fixture
async def admin(session: AsyncSession) -> User:
    """Администратор: настройки платформы и расход."""
    user = User(
        email="admin@shakhbanov.org",
        display_name="Администратор",
        slug="admin",
        role=UserRole.ADMIN,
    )
    user.settings = UserSettings()
    session.add(user)
    await session.commit()
    return user


@pytest.fixture
async def category(session: AsyncSession) -> Category:
    """Раздел «Статистика»."""
    item = Category(slug="statistics", name_ru="СТАТИСТИКА", name_en="STATISTICS")
    session.add(item)
    await session.commit()
    return item


@pytest.fixture
async def series(session: AsyncSession) -> Series:
    """Серия «Временные ряды с нуля»."""
    item = Series(
        slug="time-series-from-scratch",
        title_ru="Временные ряды с нуля",
        title_en="Time series from scratch",
    )
    session.add(item)
    await session.commit()
    return item
