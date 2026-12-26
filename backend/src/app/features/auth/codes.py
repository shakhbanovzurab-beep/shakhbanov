"""Одноразовые коды из письма: выпуск, проверка и погашение.

Отделены от `AuthService` намеренно. Код из письма служит трём разным вещам —
входу, подтверждению нового адреса и подтверждению удаления аккаунта, — и это
единственное, что у них общее. Пока выпуск и проверка жили внутри сервиса
аутентификации, каждое новое применение кода добавляло туда ещё пару методов,
хотя ко входу оно отношения не имело.

Гарантия у модуля одна и она важнее удобства: на аккаунт в каждый момент
действует не больше одного непогашенного кода. Два действующих кода удваивают
шанс перебора и путают читателя, у которого в почте лежат два письма.
"""

from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AuthenticationError, RateLimitedError
from app.core.logging import get_logger
from app.core.mail import deliver
from app.core.security import (
    hash_password,
    new_numeric_code,
    verify_and_update,
    waste_password_time,
)
from app.features.auth.models import LoginCode
from app.features.users.emails import account_delete_code_letter, email_change_confirm_letter
from app.features.users.models import User

log = get_logger(__name__)

# Длина кода из письма. Шесть цифр — привычный формат; защиту от перебора даёт
# не длина, а счётчик попыток и срок жизни.
CODE_LENGTH: Final = 6
MAX_CODE_ATTEMPTS: Final = 5


class LoginCodes:
    """Коды подтверждения: один действующий на аккаунт."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def issue(self, user: User) -> str:
        """Выпускает код, гася прежние непогашенные.

        Хранится хеш, а не сам код: шести цифр в открытом виде в базе
        достаточно, чтобы утечка дампа стала входом в чужие аккаунты.
        """
        now = datetime.now(UTC)
        await self._session.execute(
            update(LoginCode)
            .where(LoginCode.user_id == user.id, LoginCode.used_at.is_(None))
            .values(used_at=now),
        )
        code = new_numeric_code(CODE_LENGTH)
        self._session.add(
            LoginCode(
                user_id=user.id,
                code_hash=await hash_password(code),
                expires_at=now + timedelta(seconds=settings.login_code_ttl_seconds),
            ),
        )
        await self._session.commit()
        return code

    async def check(self, user: User, code: str) -> None:
        """Проверяет и гасит код подтверждения; токенов не выдаёт.

        Отличается от входа по коду ровно этим: там код — это вход, здесь —
        подтверждение личности внутри уже открытой сессии.
        """
        now = datetime.now(UTC)
        stored = await self._session.scalar(
            select(LoginCode)
            .where(LoginCode.user_id == user.id, LoginCode.used_at.is_(None))
            .order_by(LoginCode.created_at.desc()),
        )
        if stored is None or not stored.is_usable(now):
            await waste_password_time()
            raise AuthenticationError("Код неверен или устарел", code="code_invalid")
        if stored.attempts >= MAX_CODE_ATTEMPTS:
            stored.used_at = now
            await self._session.commit()
            raise RateLimitedError.after(
                settings.login_code_ttl_seconds,
                "Слишком много попыток, запросите новый код",
                code="code_attempts",
            )
        valid, _ = await verify_and_update(code.strip(), stored.code_hash)
        if not valid:
            stored.attempts += 1
            await self._session.commit()
            raise AuthenticationError("Код неверен или устарел", code="code_invalid")
        stored.used_at = now
        await self._session.commit()

    async def send_for_action(self, user: User, purpose: str) -> str:
        """Отправляет код подтверждения действия — любому аккаунту.

        Сайт входит только по коду из письма, и подтверждает необратимое
        действие тот же способ: владение адресом. Пароль, заведённый раньше,
        интерфейс больше не спрашивает, и отказ аккаунту с паролем закрыл бы
        ему смену почты и удаление аккаунта.

        Письмо называет действие. «Код подтверждения» без объяснения, что им
        подтвердят, — ровно то письмо, по которому шесть цифр диктуют по
        телефону постороннему.
        """
        code = await self.issue(user)
        letter = (
            email_change_confirm_letter(user.locale, code, settings.login_code_ttl_seconds)
            if purpose == "change_email"
            else account_delete_code_letter(user.locale, code, settings.login_code_ttl_seconds)
        )
        await deliver(
            to=user.email,
            subject=letter.subject,
            text=letter.text,
            html=letter.html,
        )
        log.info("confirm_code_sent", user_id=str(user.id), purpose=purpose)
        return "sent"
