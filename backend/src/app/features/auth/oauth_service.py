"""Вход и привязка через сторонние сервисы.

Три сценария, и различает их наличие привязки и наличие сессии.

Привязка есть — это вход: аккаунт находится по паре «провайдер + субъект», и
ни почта, ни имя из ответа провайдера ни на что не влияют. Именно поэтому
ключом служит субъект: почту у провайдера меняют, и вход по ней означал бы,
что чужой аккаунт достаётся занявшему освободившийся адрес.

Привязки нет, а читатель вошёл — это подключение: профиль привязывается к
текущему аккаунту. Чужой профиль, уже привязанный к другому аккаунту,
отвергается: иначе один профиль Google открывал бы два разных аккаунта.

Привязки нет и читатель не вошёл — это узнавание по почте или регистрация.

- Почта, которую **подтвердил провайдер** (Яндекс, VK ID по решению
  владельца, Google с `email_verified`), совпавшая с аккаунтом, привязывает
  профиль сразу: в этом смысл быстрых кнопок, и провайдер уже доказал
  владение ящиком. Второй фактор аккаунта при этом не обходится — вход по
  привязке всё равно спрашивает его. Аккаунт с неподтверждённой у нас
  почтой привязку получает, но теряет пароль: его задал тот, кто так и не
  доказал владение ящиком, — возможно, заранее, в расчёте на настоящего
  владельца.
- Почта, которой провайдер **не** подтверждал (GitHub), ничего не открывает
  сама: совпадение лишь предлагает привязку, а подтверждает её код из
  письма на почту нашего аккаунта, введённый в том же браузере.
- Совпадения нет — это регистрация, и она ждёт согласий (`SignupRequired`):
  аккаунт заводит `oauth_signup` после галочки «согласен на обработку
  данных».
"""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AuthenticationError, ConflictError
from app.core.logging import get_logger
from app.core.mail import deliver
from app.features.auth.codes import LoginCodes
from app.features.auth.emails import oauth_link_code_letter
from app.features.auth.models import OAuthAccount
from app.features.auth.oauth import ExternalProfile
from app.features.auth.oauth_providers import title_of
from app.features.auth.oauth_state import PendingLink
from app.features.auth.two_factor import TwoFactorService
from app.features.users.models import User

log = get_logger(__name__)


class LinkRequired(Exception):  # noqa: N818 — развилка входа, а не ошибка
    """Почта профиля совпала с аккаунтом: нужна привязка по коду из письма."""

    def __init__(self, user: User) -> None:
        super().__init__("oauth_link_required")
        self.user = user


class SignupRequired(Exception):  # noqa: N818 — развилка входа, а не ошибка
    """Аккаунта нет: новый читатель сначала даёт согласия."""

    def __init__(self, profile: ExternalProfile) -> None:
        super().__init__("oauth_signup_required")
        self.profile = profile


class OAuthService:
    """Находит, заводит и привязывает аккаунты по профилю провайдера."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def linked(self, user_id: UUID) -> list[OAuthAccount]:
        """Привязки читателя для вкладки «Безопасность»."""
        rows = await self._session.scalars(
            select(OAuthAccount)
            .where(OAuthAccount.user_id == user_id)
            .order_by(OAuthAccount.created_at),
        )
        return list(rows.all())

    async def sign_in(self, profile: ExternalProfile) -> User:
        """Находит аккаунт по профилю провайдера или объявляет развилку.

        `LinkRequired` — нужен код из письма, `SignupRequired` — нужны
        согласия нового читателя.
        """
        profile = normalized(profile)
        linked = await self._by_subject(profile)
        if linked is not None:
            user = await self._session.get(User, linked.user_id)
            if user is None or not user.is_active:
                raise ConflictError("Аккаунт отключён", code="account_disabled")
            # Почта у провайдера могла измениться: показываем в кабинете
            # актуальную, но входом она по-прежнему не управляет.
            linked.email = profile.email
            await self._session.commit()
            return user

        existing = (
            await self._session.scalar(
                select(User).where(func.lower(User.email) == profile.email),
            )
            if profile.email is not None
            else None
        )
        if existing is None:
            raise SignupRequired(profile)
        if profile.email_verified:
            return await self._adopt(existing, profile)
        if await self._may_link_by_email(existing):
            raise LinkRequired(existing)
        raise ConflictError(
            "Этот адрес уже занят. Войдите обычным способом и подключите сервис в кабинете.",
            code="oauth_email_taken",
        )

    async def _adopt(self, user: User, profile: ExternalProfile) -> User:
        """Привязывает профиль с подтверждённой провайдером почтой к аккаунту."""
        if not user.is_active:
            raise ConflictError("Аккаунт отключён", code="account_disabled")
        if user.email_verified_at is None:
            user.email_verified_at = datetime.now(UTC)
            user.password_hash = None
            log.info("oauth_adopt_verified_email", user_id=str(user.id))
        await self.link(user, profile)
        return user

    async def offer_link(self, user: User, provider: str) -> None:
        """Шлёт на почту аккаунта код подтверждения привязки."""
        code = await LoginCodes(self._session).issue(user)
        letter = oauth_link_code_letter(user.locale, code, title_of(provider))
        await deliver(to=user.email, subject=letter.subject, text=letter.text, html=letter.html)
        log.info("oauth_link_offered", user_id=str(user.id), provider=provider)

    async def confirm_link(self, pending: PendingLink, code: str) -> tuple[User, bool]:
        """Привязывает профиль, дождавшийся кода из письма.

        Возвращает аккаунт и признак того, что почта подтверждена впервые, то
        есть регистрация завершилась только сейчас. Условия привязки
        проверяются заново: за минуты ожидания у аккаунта мог появиться
        второй фактор.
        """
        user = await self._session.get(User, pending.user_id)
        if user is None or not await self._may_link_by_email(user):
            raise AuthenticationError("Начните вход заново", code="oauth_link_missing")
        await LoginCodes(self._session).check(user, code)
        first_time = user.email_verified_at is None
        if first_time:
            user.email_verified_at = datetime.now(UTC)
            user.password_hash = None
            log.info("oauth_link_verified_email", user_id=str(user.id))
        await self.link(
            user,
            ExternalProfile(
                provider=pending.provider,
                subject=pending.subject,
                email=pending.email,
                display_name=None,
            ),
        )
        return user, first_time

    async def link(self, user: User, profile: ExternalProfile) -> OAuthAccount:
        """Подключает профиль провайдера к текущему аккаунту."""
        existing = await self._by_subject(profile)
        if existing is not None:
            if existing.user_id == user.id:
                return existing
            raise ConflictError(
                "Этот профиль уже подключён к другому аккаунту",
                code="oauth_subject_taken",
            )
        account = OAuthAccount(
            user_id=user.id,
            provider=profile.provider,
            subject=profile.subject,
            email=profile.email,
        )
        self._session.add(account)
        await self._session.commit()
        log.info("oauth_linked", user_id=str(user.id), provider=profile.provider)
        return account

    async def unlink(self, user: User, provider: str) -> None:
        """Отключает провайдера.

        Последний способ входа отключить нельзя. Аккаунт, заведённый через
        сервис, не имеет ни пароля, ни подтверждённой почты — отключив
        единственную привязку, читатель запер бы себя снаружи, и вернуть его
        смог бы только владелец сайта руками.
        """
        account = await self._session.scalar(
            select(OAuthAccount).where(
                OAuthAccount.user_id == user.id,
                OAuthAccount.provider == provider,
            ),
        )
        if account is None:
            return
        if not await self._has_other_way_in(user, provider):
            raise ConflictError(
                "Это единственный способ войти. Сначала задайте пароль.",
                code="oauth_last_method",
            )
        await self._session.delete(account)
        await self._session.commit()
        log.info("oauth_unlinked", user_id=str(user.id), provider=provider)

    async def _has_other_way_in(self, user: User, provider: str) -> bool:
        """Останется ли читателю чем войти после отключения провайдера."""
        if user.password_hash is not None:
            return True
        # Подтверждённая почта — это вход по коду из письма.
        if user.email_verified_at is not None:
            return True
        others = (
            await self._session.scalar(
                select(func.count())
                .select_from(OAuthAccount)
                .where(
                    OAuthAccount.user_id == user.id,
                    OAuthAccount.provider != provider,
                ),
            )
        ) or 0
        return others > 0

    async def _may_link_by_email(self, user: User) -> bool:
        """Можно ли предложить аккаунту привязку по коду из письма."""
        if not user.is_active:
            return False
        return not await TwoFactorService(self._session).is_required(user)

    async def _by_subject(self, profile: ExternalProfile) -> OAuthAccount | None:
        """Привязка по паре «провайдер + субъект»."""
        account: OAuthAccount | None = await self._session.scalar(
            select(OAuthAccount).where(
                OAuthAccount.provider == profile.provider,
                OAuthAccount.subject == profile.subject,
            ),
        )
        return account


def normalized(profile: ExternalProfile) -> ExternalProfile:
    """Профиль с почтой в нижнем регистре: адреса сравниваются без его учёта."""
    if profile.email is None:
        return profile
    return replace(profile, email=profile.email.strip().lower() or None)
