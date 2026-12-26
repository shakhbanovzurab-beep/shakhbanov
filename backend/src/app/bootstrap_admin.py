"""Создание или обновление учётной записи администратора из окружения.

Запускается при развёртывании: `python -m app.bootstrap_admin`. Пароль
берётся из переменных окружения и в репозиторий не попадает.
"""

import asyncio
import sys
from datetime import UTC, datetime

from slugify import slugify
from sqlalchemy import func, select

from app import models as _models  # noqa: F401 — регистрирует связи между слайсами
from app.core.config import settings
from app.core.db import session_factory
from app.core.logging import configure_logging, get_logger
from app.core.security import hash_password
from app.features.users.models import User, UserSettings
from app.shared.enums import UserRole

log = get_logger(__name__)

MIN_PASSWORD_LENGTH = 12


async def bootstrap() -> int:
    """Заводит администратора или поднимает права существующему аккаунту."""
    configure_logging()

    if settings.admin_email is None or settings.admin_password is None:
        log.error("admin_bootstrap_skipped", reason="ADMIN_EMAIL и ADMIN_PASSWORD не заданы")
        return 1

    password = settings.admin_password.get_secret_value()
    if len(password) < MIN_PASSWORD_LENGTH:
        log.error(
            "admin_bootstrap_refused",
            reason=f"пароль короче {MIN_PASSWORD_LENGTH} символов",
        )
        return 1

    email = settings.admin_email.strip().lower()

    async with session_factory() as session:
        user = await session.scalar(select(User).where(func.lower(User.email) == email))

        if user is None:
            user = User(
                email=email,
                password_hash=await hash_password(password),
                display_name="Зураб Шахбанов",
                slug=slugify(email.split("@")[0], max_length=100) or "admin",
                role=UserRole.ADMIN,
                email_verified_at=datetime.now(UTC),
            )
            user.settings = UserSettings()
            session.add(user)
            action = "created"
        else:
            user.password_hash = await hash_password(password)
            user.role = UserRole.ADMIN
            user.is_active = True
            action = "updated"

        await session.commit()

    log.info("admin_bootstrap_done", action=action, email=email)
    return 0


def main() -> None:
    """Точка входа: `python -m app.bootstrap_admin`."""
    sys.exit(asyncio.run(bootstrap()))


if __name__ == "__main__":
    main()
