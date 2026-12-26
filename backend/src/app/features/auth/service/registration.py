"""Регистрация: аккаунт, согласия и письмо с кодом подтверждения."""

from datetime import UTC, datetime

from slugify import slugify
from sqlalchemy import select

from app.core.logging import get_logger
from app.core.mail import deliver
from app.core.security import hash_password
from app.features.auth.emails import login_code_letter, welcome_letter
from app.features.auth.service.base import AuthServiceBase
from app.features.users.mailing import consent
from app.features.users.mailing.models import ConsentSource
from app.features.users.models import User
from app.shared.context import RequestContext
from app.shared.enums import Locale

log = get_logger(__name__)

# Имя аккаунта, заведённого одной почтой. Из адреса оно не выводится: имя
# видно под комментариями, и часть адреса в подписи — утечка. Читатель
# меняет его в профиле.
DEFAULT_NAME: dict[Locale, str] = {Locale.RU: "Читатель", Locale.EN: "Reader"}


class AuthRegistration(AuthServiceBase):
    """Заводит аккаунт и отправляет письмо с подтверждением."""

    async def _unique_slug(self, display_name: str) -> str:
        """Подбирает свободный слаг профиля."""
        base = slugify(display_name, max_length=100) or "reader"
        candidate = base
        suffix = 1
        while await self._session.scalar(select(User.id).where(User.slug == candidate)):
            suffix += 1
            candidate = f"{base}-{suffix}"
        return candidate

    async def register(
        self,
        email: str,
        password: str,
        display_name: str,
        ctx: RequestContext,
        *,
        marketing_consent: bool = False,
    ) -> None:
        """Заводит аккаунт, фиксирует согласия и отправляет письмо с подтверждением.

        Токенов не выдаёт: пока адрес не подтверждён, аккаунта для сайта нет.
        Подтверждает регистрацию код из письма — он же выполняет вход. Иначе
        любой мог бы завести аккаунт на чужой адрес и сразу им пользоваться,
        а владелец адреса узнал бы об этом из письма.

        Ответ одинаков во всех случаях, включая занятый адрес. Прежняя версия
        отвечала на занятый адрес отдельным кодом ошибки — и превращала форму
        регистрации в перечислитель зарегистрированных адресов. Владельцу
        занятого адреса уходит письмо о попытке регистрации: он узнаёт о ней
        от нас, а не от того, кто её предпринял.
        """
        now = datetime.now(UTC)
        existing = await self._find_by_email(email)
        if existing is not None:
            if existing.email_verified_at is not None:
                await self._warn_existing_account(existing)
                return
            # Неподтверждённый аккаунт регистрацией не считается: если письмо
            # не дошло или устарело, начать заново должно быть можно.
            await self._restart_registration(
                existing,
                password,
                display_name,
                ctx,
                marketing_consent=marketing_consent,
                now=now,
            )
            await self._session.flush()
            await self._send_welcome(existing)
            return

        user = User(
            email=email.strip().lower(),
            password_hash=await hash_password(password),
            display_name=display_name.strip(),
            slug=await self._unique_slug(display_name),
            locale=ctx.locale,
            # Согласие с документами сайта обязательно, поэтому до сюда доходят
            # только запросы, где галочка стоит: схема отвергает остальные.
            terms_accepted_at=now,
            consent_ip=ctx.ip_address,
        )
        self._record_marketing(user, ctx, marketing_consent=marketing_consent, now=now)
        self._session.add(user)
        await self._session.flush()

        await self._send_welcome(user)

    async def start_with_email(
        self,
        email: str,
        ctx: RequestContext,
        *,
        marketing_consent: bool = False,
    ) -> None:
        """Единый вход по почте: код входа знакомому адресу, регистрация — новому.

        Пароля нет ни на одном пути: аккаунт подтверждает и открывает код из
        письма. Ответ одинаков во всех случаях — снаружи не видно, был ли
        адрес зарегистрирован. Неподтверждённый аккаунт регистрацией не
        считается и начинается заново: письмо могло не дойти.
        """
        now = datetime.now(UTC)
        existing = await self._find_by_email(email)
        if existing is not None and existing.email_verified_at is not None:
            if existing.is_active:
                letter = login_code_letter(existing.locale, await self._codes.issue(existing))
                await deliver(
                    to=existing.email, subject=letter.subject, text=letter.text, html=letter.html
                )
            return
        user = existing or User(
            email=email.strip().lower(),
            display_name=DEFAULT_NAME[ctx.locale],
            slug=await self._unique_slug("reader"),
        )
        self._record_consent(user, ctx, marketing_consent=marketing_consent, now=now)
        if existing is None:
            self._session.add(user)
        await self._session.flush()
        await self._send_welcome(user)

    def _record_consent(
        self,
        user: User,
        ctx: RequestContext,
        *,
        marketing_consent: bool,
        now: datetime,
    ) -> None:
        """Согласия и язык писем — с той попытки, которая дойдёт до кода."""
        user.locale = ctx.locale
        user.terms_accepted_at = now
        user.consent_ip = ctx.ip_address
        self._record_marketing(user, ctx, marketing_consent=marketing_consent, now=now)

    def _record_marketing(
        self,
        user: User,
        ctx: RequestContext,
        *,
        marketing_consent: bool,
        now: datetime,
    ) -> None:
        """Второй чекбокс формы — согласие на информационные письма.

        Отдельного тумблера в кабинете для него нет, его роль играет
        дайджест: согласие и тумблер меняются вместе и с записью в журнал.
        """
        consent.apply_choice(
            self._session,
            user,
            marketing_consent,
            ConsentSource.SIGNUP,
            ip=ctx.ip_address,
            now=now,
        )

    async def _warn_existing_account(self, user: User) -> None:
        """Сообщает владельцу подтверждённого адреса о попытке регистрации."""
        log.info("register_on_existing_account", user_id=str(user.id))
        letter = login_code_letter(user.locale, await self._codes.issue(user))
        await deliver(
            to=user.email,
            subject=letter.subject,
            text=letter.text,
            html=letter.html,
        )

    async def _restart_registration(
        self,
        user: User,
        password: str,
        display_name: str,
        ctx: RequestContext,
        *,
        marketing_consent: bool,
        now: datetime,
    ) -> None:
        """Переписывает данные неподтверждённого аккаунта под новую попытку.

        Слаг остаётся прежним: он уже уникален, а видит его только владелец
        после подтверждения.
        """
        user.password_hash = await hash_password(password)
        user.display_name = display_name.strip()
        self._record_consent(user, ctx, marketing_consent=marketing_consent, now=now)

    async def _send_welcome(self, user: User) -> None:
        """Первое письмо: приветствие и код подтверждения.

        Ссылки в письме нет: регистрация подтверждается только кодом. Код
        переносится глазами и потому работает везде — в корпоративной почте,
        на другом устройстве, в клиенте, который предзагружает ссылки.
        """
        letter = welcome_letter(
            user.locale,
            user.display_name,
            await self._codes.issue(user),
        )
        await deliver(
            to=user.email,
            subject=letter.subject,
            text=letter.text,
            html=letter.html,
        )
