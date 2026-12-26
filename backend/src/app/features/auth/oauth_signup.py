"""Регистрация через сторонний сервис — после согласий, а не до них.

Новый читатель, вернувшийся от Яндекса или VK ID, ещё не дал согласия на
обработку данных: нажатие фирменной кнопки — это вход, а не согласие с
документами сайта. Поэтому аккаунт здесь заводится только по второму
запросу — с обязательной галочкой «согласен на обработку персональных
данных» и необязательной «согласен на информационные рассылки». До этого
профиль ждёт в подписанной cookie браузера (`oauth_state`), и в базе от него
не остаётся ничего.

Согласия записываются тем же путём, что и при регистрации по почте:
`terms_accepted_at` с адресом, рассылка — через журнал согласий
`users.mailing.consent`. Второй дороги к журналу быть не должно: проверка
согласий и отзыв по ссылке из письма смотрят только туда.
"""

from datetime import UTC, datetime

from slugify import slugify
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.core.logging import get_logger
from app.features.auth.models import OAuthAccount
from app.features.auth.oauth import ExternalProfile
from app.features.auth.oauth_service import (
    LinkRequired,
    OAuthService,
    SignupRequired,
    normalized,
)
from app.features.users.mailing import consent
from app.features.users.mailing.models import ConsentSource
from app.features.users.models import User, UserSettings
from app.shared.context import RequestContext

log = get_logger(__name__)


class OAuthSignup:
    """Заводит аккаунт по профилю провайдера и согласиям читателя."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def register(
        self,
        profile: ExternalProfile,
        ctx: RequestContext,
        *,
        marketing_consent: bool,
    ) -> User:
        """Заводит аккаунт с согласиями и привязкой.

        Пока читатель ставил галочки, профиль мог успеть привязаться или его
        адрес — занять аккаунт (вторая вкладка, повторная отправка формы).
        Тогда решает обычный вход, а второй аккаунт не заводится.

        Подтверждённый провайдером адрес сразу становится подтверждённой
        почтой аккаунта. Неподтверждённый (GitHub) ждёт кода из письма:
        аккаунт заводится, профиль привязывается после кода (`LinkRequired`).
        Профиль без адреса получает служебный.
        """
        profile = normalized(profile)
        try:
            return await OAuthService(self._session).sign_in(profile)
        except SignupRequired:
            pass

        user = await self._create(profile, ctx, marketing_consent=marketing_consent)
        if profile.email is not None and not profile.email_verified:
            raise LinkRequired(user)
        self._session.add(
            OAuthAccount(
                user_id=user.id,
                provider=profile.provider,
                subject=profile.subject,
                email=profile.email,
            ),
        )
        await self._session.commit()
        log.info("oauth_registered", user_id=str(user.id), provider=profile.provider)
        return user

    async def _create(
        self,
        profile: ExternalProfile,
        ctx: RequestContext,
        *,
        marketing_consent: bool,
    ) -> User:
        """Строка аккаунта с согласиями; привязку добавляет вызывающий."""
        now = datetime.now(UTC)
        display_name = profile.display_name or (
            profile.email.split("@")[0] if profile.email else "Читатель"
        )
        address = profile.email or f"{profile.provider}-{profile.subject}@users.noreply"
        if await self._session.scalar(select(User.id).where(func.lower(User.email) == address)):
            # Служебный адрес занят прежним аккаунтом того же профиля, от
            # которого сервис отключили: второй заводить нельзя.
            raise ConflictError(
                "Этот адрес уже занят. Войдите обычным способом и подключите сервис в кабинете.",
                code="oauth_email_taken",
            )
        user = User(
            email=address,
            display_name=display_name[:120],
            slug=await self._unique_slug(display_name),
            locale=ctx.locale,
            email_verified_at=now if profile.email_verified else None,
            terms_accepted_at=now,
            consent_ip=ctx.ip_address,
        )
        user.settings = UserSettings(email_digest=False)
        self._session.add(user)
        consent.apply_choice(
            self._session,
            user,
            marketing_consent,
            ConsentSource.SIGNUP,
            ip=ctx.ip_address,
            now=now,
        )
        await self._session.commit()
        await self._session.refresh(user)
        return user

    async def _unique_slug(self, display_name: str) -> str:
        """Подбирает свободный слаг профиля."""
        base = slugify(display_name, max_length=100) or "reader"
        candidate = base
        suffix = 1
        while await self._session.scalar(select(User.id).where(User.slug == candidate)):
            suffix += 1
            candidate = f"{base}-{suffix}"
        return candidate
