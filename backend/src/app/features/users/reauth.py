"""Подтверждение личности перед критическим действием.

Функция модуля, а не метод сервиса: подтверждения требуют и смена почты, и
удаление аккаунта, и живут они в разных сервисах. Копия проверки в каждом
означала бы, что однажды одна из них ослабнет и никто этого не заметит.

Правило одно: живой сессии недостаточно. Access-токен живёт четверть часа и
после кражи открывает кабинет, а смена почты и удаление аккаунта необратимы.

Подтверждает код, который читатель перед этим запросил на свой же адрес, —
от любого аккаунта. Сайт входит только по коду из письма, и пароля
интерфейс больше не спрашивает нигде: требовать его здесь значило бы
закрыть смену почты и удаление аккаунта всем, кто заводил пароль раньше.
Пароль по-прежнему принимается от аккаунта, у которого он есть, — ради
клиентов API, а не интерфейса.
"""

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AuthenticationError
from app.core.security import verify_and_update, waste_password_time
from app.features.auth.codes import LoginCodes
from app.features.auth.models import OAuthAccount
from app.features.users.models import User


async def require_reauth(
    session: AsyncSession,
    user: User,
    password: str | None,
    code: str | None = None,
) -> None:
    """Пропускает дальше только владельца аккаунта."""
    if code:
        await LoginCodes(session).check(user, code)
        return
    if password:
        if user.password_hash is None:
            # Пароля у аккаунта нет — сверять нечего, но ответить мгновенно
            # значит рассказать об этом любому, кто дошёл до этой ручки.
            await waste_password_time()
            raise AuthenticationError("Неверный пароль", code="bad_credentials")
        valid, _ = await verify_and_update(password, user.password_hash)
        if not valid:
            raise AuthenticationError("Неверный пароль", code="bad_credentials")
        return
    raise AuthenticationError(
        "Запросите код подтверждения на почту",
        code="code_required",
    )


async def signs_in_with_service(session: AsyncSession, user: User) -> bool:
    """Входит ли читатель через сторонний сервис (Яндекс ID, VK ID).

    Такому читателю удаление аккаунта подтверждается одной своей почтой —
    решение владельца сайта от 12.10.2026: кода из письма он может не
    получить никогда (почту подтвердил провайдер, а ящиком читатель не
    пользуется), а пароля у него нет. Цена известна и принята: украденная
    сессия такого аккаунта удаляет его, если знает адрес — а он виден в
    самом кабинете.
    """
    linked = await session.scalar(
        select(exists().where(OAuthAccount.user_id == user.id)),
    )
    return bool(linked)
