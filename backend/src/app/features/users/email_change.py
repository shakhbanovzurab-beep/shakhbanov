"""Смена почты аккаунта: заявка, подтверждение и отмена.

Отдельный сервис, а не пара методов в профиле. Смена адреса — это не правка
поля: у неё своё состояние (открытая заявка), свои сроки, свой счётчик
попыток и своя защита от злоупотребления. Держать всё это рядом с «сохранить
имя» значило бы получить сервис профиля, который на две трети состоит из
работы с почтой.

Порядок шагов продиктован безопасностью, а не удобством. Почта — это ключ от
аккаунта: вход по коду идёт на неё же. Поэтому смена подтверждается дважды.
Сначала читатель доказывает, что он владелец аккаунта, — паролем или (если
пароля нет) кодом на текущий адрес; это отсекает сценарий «угнанная вкладка
уводит аккаунт». Потом — кодом на новый адрес, что доказывает владение новым
ящиком. Прежний адрес получает письмо на обоих шагах и может отменить смену.
"""

from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings as app_settings
from app.core.errors import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    RateLimitedError,
)
from app.core.logging import get_logger
from app.core.mail import deliver
from app.core.security import hash_password, new_numeric_code, verify_and_update
from app.features.auth.codes import CODE_LENGTH
from app.features.notifications.service import NotificationService
from app.features.users import emails
from app.features.users.models import EmailChangeRequest, User
from app.features.users.reauth import require_reauth
from app.features.users.schemas import EmailChangeStart, PendingEmailChange
from app.shared.context import RequestContext
from app.shared.enums import NotificationKind

log = get_logger(__name__)

# Сколько раз письмо с кодом уходит по одной заявке. Без потолка кнопка
# «отправить ещё раз» превращает кабинет в бесплатный отправитель писем на
# любой чужой адрес.
MAX_EMAIL_CHANGE_SENDS: Final = 5
# Попытки ввода кода подтверждения — как у входа: шесть цифр без счётчика
# перебираются за минуты.
MAX_EMAIL_CHANGE_ATTEMPTS: Final = 5
# Столько ждём между письмами по одной заявке: почтовый ящик не должен
# наполняться кодами со скоростью нажатий на кнопку.
RESEND_COOLDOWN: Final = timedelta(seconds=60)


class EmailChangeService:
    """Заявки на смену адреса аккаунта."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _view(request: EmailChangeRequest) -> PendingEmailChange:
        """Начатая смена почты глазами кабинета."""
        return PendingEmailChange(
            new_email=request.new_email,
            expires_at=request.expires_at,
            sends_left=max(0, MAX_EMAIL_CHANGE_SENDS - request.sends),
        )

    async def pending(self, user_id: UUID) -> EmailChangeRequest | None:
        """Заявка на смену почты, которая ещё ждёт кода."""
        request = await self._session.scalar(
            select(EmailChangeRequest)
            .where(
                EmailChangeRequest.user_id == user_id,
                EmailChangeRequest.used_at.is_(None),
                EmailChangeRequest.cancelled_at.is_(None),
            )
            .order_by(EmailChangeRequest.created_at.desc()),
        )
        if request is None or not request.is_open(datetime.now(UTC)):
            return None
        return request

    async def pending_view(self, user_id: UUID) -> PendingEmailChange | None:
        """То же для кабинета: готовая к показу запись или ничего."""
        request = await self.pending(user_id)
        return None if request is None else self._view(request)

    async def start(
        self,
        user: User,
        payload: EmailChangeStart,
        ctx: RequestContext,
    ) -> PendingEmailChange:
        """Начинает смену адреса: код уходит на новый, предупреждение — на старый.

        Ответ одинаков и для свободного адреса, и для занятого. Иначе кабинет
        становится перечислителем зарегистрированных адресов, причём удобнее
        формы входа: там хотя бы есть капча. Владельцу занятого адреса уходит
        письмо о попытке — он узнаёт о ней от нас, а не от того, кто её
        предпринял.
        """
        await require_reauth(self._session, user, payload.password, code=payload.code)

        candidate = payload.new_email.strip().lower()
        if candidate == user.email.strip().lower():
            raise ConflictError("Это и есть текущий адрес", code="email_unchanged")

        now = datetime.now(UTC)
        await self._close_open(user.id, now)

        code = new_numeric_code(CODE_LENGTH)
        request = EmailChangeRequest(
            user_id=user.id,
            new_email=candidate,
            code_hash=await hash_password(code),
            expires_at=now + timedelta(seconds=app_settings.login_code_ttl_seconds),
            requested_ip=ctx.ip_address,
        )
        self._session.add(request)
        await self._session.commit()

        await self._send_change_code(user, request, code)
        await self._notify_old_address(user, candidate)
        log.info("email_change_started", user_id=str(user.id))
        return self._view(request)

    async def resend(self, user: User) -> PendingEmailChange:
        """Отправляет код по начатой заявке ещё раз."""
        request = await self.pending(user.id)
        if request is None:
            raise NotFoundError("Смена почты не начата", code="email_change_absent")
        if request.sends >= MAX_EMAIL_CHANGE_SENDS:
            raise RateLimitedError.after(
                int(RESEND_COOLDOWN.total_seconds()),
                "Письмо отправлялось слишком много раз — начните смену заново",
                code="email_change_sends",
            )
        since = datetime.now(UTC) - request.updated_at
        if since < RESEND_COOLDOWN:
            raise RateLimitedError.after(
                int((RESEND_COOLDOWN - since).total_seconds()),
                "Письмо уже отправлено — подождите минуту",
                code="email_change_cooldown",
            )

        request.sends += 1
        # Код выпускается заново: прежний мог быть подсмотрен, а срок жизни
        # заявки не должен продлеваться бесконечно повторными отправками.
        code = new_numeric_code(CODE_LENGTH)
        request.code_hash = await hash_password(code)
        request.attempts = 0
        await self._session.commit()
        await self._send_change_code(user, request, code)
        return self._view(request)

    async def confirm(self, user: User, code: str) -> User:
        """Подтверждает новый адрес кодом из письма."""
        request = await self.pending(user.id)
        if request is None:
            raise NotFoundError(
                "Смена почты не начата или код устарел",
                code="email_change_absent",
            )
        if request.attempts >= MAX_EMAIL_CHANGE_ATTEMPTS:
            request.cancelled_at = datetime.now(UTC)
            await self._session.commit()
            raise RateLimitedError.after(
                app_settings.login_code_ttl_seconds,
                "Слишком много попыток — начните смену заново",
                code="email_change_attempts",
            )

        valid, _ = await verify_and_update(code.strip(), request.code_hash)
        if not valid:
            request.attempts += 1
            await self._session.commit()
            raise AuthenticationError("Код неверен или устарел", code="code_invalid")

        # Адрес мог быть занят, пока письмо лежало в ящике. Сказать об этом
        # здесь можно прямо: код доказывает, что почтовым ящиком владеет тот,
        # кто отвечает, — перечислить чужие адреса так нельзя.
        taken = await self._session.scalar(
            select(User.id).where(
                func.lower(User.email) == request.new_email,
                User.id != user.id,
            ),
        )
        if taken is not None:
            request.cancelled_at = datetime.now(UTC)
            await self._session.commit()
            raise ConflictError("Этот адрес уже занят другим аккаунтом", code="email_taken")

        previous_email = user.email
        now = datetime.now(UTC)
        request.used_at = now
        user.email = request.new_email
        user.email_verified_at = now
        await self._session.commit()
        await self._session.refresh(user)

        letter = emails.email_changed_letter(user.locale, user.email)
        await deliver(
            to=previous_email,
            subject=letter.subject,
            text=letter.text,
            html=letter.html,
        )
        # Событие безопасности видно и там, куда читатель смотрит каждый день,
        # а не только в почтовом ящике, который он открывает раз в неделю.
        await NotificationService(self._session).notify(
            user.id,
            NotificationKind.ACCOUNT,
            payload={"excerpt": f"Адрес аккаунта изменён: {user.email}"},
            dedupe_key=f"email-changed:{request.id}",
        )
        log.info("email_changed", user_id=str(user.id))
        return user

    async def cancel(self, user: User) -> None:
        """Отменяет начатую смену почты. Идемпотентно."""
        await self._close_open(user.id, datetime.now(UTC))
        await self._session.commit()

    async def _close_open(self, user_id: UUID, now: datetime) -> None:
        """Гасит все открытые заявки читателя.

        Двух открытых заявок быть не должно: две ссылки на два разных адреса
        удваивают шанс перебора и делают вопрос «куда переезжает аккаунт»
        вопросом порядка ответов.
        """
        await self._session.execute(
            update(EmailChangeRequest)
            .where(
                EmailChangeRequest.user_id == user_id,
                EmailChangeRequest.used_at.is_(None),
                EmailChangeRequest.cancelled_at.is_(None),
            )
            .values(cancelled_at=now),
        )

    async def _send_change_code(
        self,
        user: User,
        request: EmailChangeRequest,
        code: str,
    ) -> None:
        """Отправляет код на новый адрес — или предупреждение, если он занят.

        Занятый адрес получает не код, а извещение своему владельцу. Кода он
        не увидит, а запросивший не увидит разницы: обе ветки отвечают
        одинаково и тратят одинаковое время.
        """
        taken = await self._session.scalar(
            select(User.id).where(
                func.lower(User.email) == request.new_email,
                User.id != user.id,
            ),
        )
        if taken is not None:
            log.info("email_change_to_taken_address", user_id=str(user.id))
            letter = emails.email_change_started_letter(user.locale, request.new_email)
        else:
            letter = emails.email_change_code_letter(
                user.locale,
                code,
                app_settings.login_code_ttl_seconds,
            )
        await deliver(
            to=request.new_email,
            subject=letter.subject,
            text=letter.text,
            html=letter.html,
        )

    async def _notify_old_address(self, user: User, new_email: str) -> None:
        """Сообщает прежнему адресу о начатой смене."""
        letter = emails.email_change_started_letter(user.locale, new_email)
        await deliver(
            to=user.email,
            subject=letter.subject,
            text=letter.text,
            html=letter.html,
        )
