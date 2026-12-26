"""Вход: паролем и кодом из письма."""

from datetime import UTC, datetime

from sqlalchemy import select

from app.core.config import settings
from app.core.errors import AuthenticationError, PermissionDeniedError, RateLimitedError
from app.core.mail import deliver
from app.core.security import verify_and_update, waste_password_time
from app.core.telegram import report_abuse
from app.features.auth.codes import MAX_CODE_ATTEMPTS
from app.features.auth.emails import login_code_letter
from app.features.auth.models import LoginCode
from app.features.auth.schemas import TokenPair
from app.features.auth.service.notices import announce_new_user
from app.features.auth.service.registration import AuthRegistration
from app.features.auth.two_factor import require_second_factor
from app.shared.context import RequestContext


class AuthSignIn(AuthRegistration):
    """Впускает по паролю и по коду; неподтверждённому шлёт письмо заново."""

    async def login(self, email: str, password: str, ctx: RequestContext) -> TokenPair:
        """Проверяет пароль и выдаёт токены; сообщение об ошибке одинаково для всех причин.

        На ветке «такого адреса нет» тратится столько же времени, сколько на
        проверку настоящего хеша. Без этого несуществующий адрес отвечал
        мгновенно, а существующий — через сотню миллисекунд, и разница
        перечисляла зарегистрированные адреса не хуже отдельного эндпоинта.
        """
        user = await self._find_by_email(email)
        if user is None or user.password_hash is None or not user.is_active:
            await waste_password_time()
            raise AuthenticationError("Неверная почта или пароль", code="bad_credentials")

        valid, updated = await verify_and_update(password, user.password_hash)
        if not valid:
            # Считается серия попыток по одному адресу, а не по одному IP:
            # подбор давно раскладывают по десяткам адресов, и счёт по IP не
            # заметил бы ничего. Владельцу сообщат, когда серия наберётся.
            await report_abuse(
                "credentials",
                identity=user.email,
                detail="Неверный пароль",
            )
            raise AuthenticationError("Неверная почта или пароль", code="bad_credentials")
        if updated is not None:
            user.password_hash = updated

        if user.email_verified_at is None:
            # Пароль верен, но адрес не подтверждён — аккаунта для сайта ещё
            # нет. Сразу шлём новое письмо: иначе читателю некуда идти за
            # кодом, а старый мог устареть.
            await self._send_welcome(user)
            raise PermissionDeniedError(
                "Подтвердите почту: мы отправили новое письмо с кодом",
                code="email_unverified",
            )

        await require_second_factor(self._session, user)
        return await self.issue_pair(user, ctx)

    async def send_login_code(self, email: str) -> None:
        """Отправляет код входа на указанный адрес.

        Для несуществующего адреса метод молча ничего не делает: письмо ушло бы
        не тому человеку, а отличие в поведении превратило бы эндпоинт в способ
        перебирать зарегистрированные адреса.
        """
        user = await self._find_by_email(email)
        if user is None or not user.is_active:
            return

        # Язык письма берём из профиля: читатель мог запросить код из чужого
        # браузера, где язык интерфейса другой.
        letter = login_code_letter(user.locale, await self._codes.issue(user))
        await deliver(
            to=user.email,
            subject=letter.subject,
            text=letter.text,
            html=letter.html,
        )

    async def consume_code(self, email: str, code: str, ctx: RequestContext) -> TokenPair:
        """Обменивает код из письма на пару токенов доступа.

        Ответ на неверный код одинаков для всех причин — нет такого аккаунта,
        код устарел, цифры не те: иначе по разнице ответов можно узнать, какие
        адреса зарегистрированы.
        """
        user = await self._find_by_email(email)
        if user is None or not user.is_active:
            await waste_password_time()
            raise AuthenticationError("Код неверен или устарел", code="code_invalid")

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
        first_time = user.email_verified_at is None
        if first_time:
            user.email_verified_at = now
        # Второй фактор проверяется и здесь. Иначе он обходится нажатием
        # «войти по коду из письма», а почта у угонщика, как правило, уже есть.
        await require_second_factor(self._session, user)
        pair = await self.issue_pair(user, ctx)
        if first_time:
            await announce_new_user(user)
        return pair.model_copy(update={"registered": first_time})
