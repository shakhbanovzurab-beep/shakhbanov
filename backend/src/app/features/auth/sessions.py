"""Живые сессии аккаунта: как они выглядят и как их завершают.

Отделены от сервиса аутентификации намеренно. Тот отвечает за то, как сессия
**появляется** — вход, ротация, выпуск токенов; здесь всё остальное: что о
сессии видит читатель и как он её обрывает. Разбор строки в понятную человеку
запись при этом остаётся чистой функцией, и проверить её можно без единой
сессии в базе.

Адрес показывается урезанным. Полный IP в кабинете — это лишняя утечка при
любом сценарии, где чужой глаз оказался у экрана: точки выхода мобильных
операторов и домашние адреса опознаются по нему однозначно. Читателю нужно
узнать своё устройство, а не провести расследование, и для этого хватает
подсети.
"""

from datetime import UTC, datetime
from ipaddress import IPv4Address, ip_address
from typing import TYPE_CHECKING, Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from user_agents import parse as parse_user_agent

from app.core.errors import AuthenticationError, NotFoundError
from app.core.security import TokenType, decode_token
from app.features.auth.models import RefreshToken
from app.features.auth.schemas import SessionRead, TokenPair
from app.features.auth.two_factor import TwoFactorService, require_second_factor
from app.features.users.models import User
from app.shared.context import RequestContext

if TYPE_CHECKING:  # pragma: no cover — только для подсказки типов
    from app.features.auth.service import AuthService

# Сколько сессий показывается в кабинете. Живых сессий у читателя единицы;
# потолок нужен на случай, когда их тысячи, — и такой случай сам по себе
# новость, а не повод отдать тысячу строк.
MAX_SESSIONS_SHOWN: Final = 50

# Сколько битов адреса остаётся видимыми: /24 для IPv4 и /48 для IPv6 — обычная
# граница «примерного местоположения» в отчётах о приватности.
_IPV4_KEEP: Final = 3
_IPV6_GROUPS_KEEP: Final = 3

_UNKNOWN: Final = "—"


def mask_ip(raw: str | None) -> str | None:
    """Урезает адрес до подсети: 203.0.113.42 → 203.0.113.x."""
    if not raw:
        return None
    try:
        parsed = ip_address(raw)
    except ValueError:
        return None
    if isinstance(parsed, IPv4Address):
        return ".".join([*raw.split(".")[:_IPV4_KEEP], "x"])
    groups = parsed.exploded.split(":")[:_IPV6_GROUPS_KEEP]
    return ":".join([*groups, "…"])


def describe_agent(user_agent: str | None) -> tuple[str, str]:
    """Браузер и операционная система строкой, пригодной для показа."""
    if not user_agent:
        return _UNKNOWN, _UNKNOWN
    parsed = parse_user_agent(user_agent)
    browser = parsed.browser.family or _UNKNOWN
    if parsed.browser.version_string:
        browser = f"{browser} {parsed.browser.version_string.split('.')[0]}"
    system = parsed.os.family or _UNKNOWN
    if parsed.os.version_string:
        system = f"{system} {parsed.os.version_string.split('.')[0]}"
    return browser, system


def describe_session(token: RefreshToken, *, is_current: bool) -> SessionRead:
    """Строка сессии для вкладки «Безопасность»."""
    browser, system = describe_agent(token.user_agent)
    return SessionRead(
        id=token.id,
        browser=browser,
        os=system,
        ip_hint=mask_ip(token.ip_address),
        created_at=token.created_at,
        last_seen_at=token.updated_at,
        expires_at=token.expires_at,
        is_current=is_current,
    )


class SessionService:
    """Список живых сессий и их завершение.

    Завершение сессии — не косметика. Отзыв refresh-токена сам по себе не
    выгоняет устройство сразу: его access-токен не хранится на сервере и живёт
    ещё четверть часа. Поэтому вместе с отзывом растёт счётчик версий — он
    обесценивает все выданные токены разом, — а текущей сессии тут же выдаётся
    новая пара. Чужое устройство остаётся без входа немедленно, своё не
    замечает ничего.
    """

    def __init__(self, session: AsyncSession, auth: "AuthService") -> None:
        self._session = session
        self._auth = auth

    async def open_for(self, user: User, ctx: RequestContext) -> TokenPair:
        """Открывает сессию читателю, чья личность уже подтверждена.

        Пользуются двое: вход через сторонний сервис и подключение сервиса к
        открытому аккаунту. Второй фактор действует и здесь — сторонний сервис
        подтверждает владение профилем у себя, но не владение вторым фактором
        нашего аккаунта, а именно это второй фактор и проверяет.
        """
        await require_second_factor(self._session, user)
        return await self._auth.issue_pair(user, ctx)

    async def complete_two_factor(
        self,
        challenge: str,
        code: str,
        ctx: RequestContext,
    ) -> TokenPair:
        """Второй шаг входа: код из приложения или резервный код.

        Challenge подписан и живёт минуты: он подтверждает, что первый шаг
        пройден именно сейчас, и ничего больше. Пароль на этом шаге не
        спрашивается снова — он уже проверен, а хранить его в браузере ради
        второго запроса было бы хуже любой защиты, которую даёт второй фактор.
        """
        payload = decode_token(challenge, TokenType.MFA_CHALLENGE)
        user = await self._session.get(User, UUID(payload["sub"]))
        if user is None or not user.is_active:
            raise AuthenticationError("Сессия входа истекла", code="mfa_challenge_invalid")
        await TwoFactorService(self._session).consume(user, code)
        return await self._auth.issue_pair(user, ctx)

    async def list_for_user(self, user_id: UUID, current_jti: str | None) -> list[SessionRead]:
        """Живые сессии читателя, свежие сверху.

        Отозванные и просроченные не показываются: вкладка «Безопасность»
        отвечает на вопрос «откуда в аккаунт войдут прямо сейчас», а не «кто
        когда-либо входил».
        """
        now = datetime.now(UTC)
        rows = (
            await self._session.scalars(
                select(RefreshToken)
                .where(
                    RefreshToken.user_id == user_id,
                    RefreshToken.revoked_at.is_(None),
                    RefreshToken.expires_at > now,
                )
                .order_by(RefreshToken.created_at.desc())
                .limit(MAX_SESSIONS_SHOWN),
            )
        ).all()
        return [describe_session(row, is_current=row.jti == current_jti) for row in rows]

    async def revoke_one(
        self,
        user: User,
        session_id: UUID,
        current_jti: str | None,
        ctx: RequestContext,
    ) -> TokenPair | None:
        """Завершает одну сессию. Возвращает новую пару, если текущая уцелела."""
        stored = await self._session.get(RefreshToken, session_id)
        if stored is None or stored.user_id != user.id:
            # Чужая сессия и несуществующая отвечают одинаково: иначе перебор
            # идентификаторов рассказывал бы, какие из них существуют.
            raise NotFoundError("Сессия не найдена")
        if stored.revoked_at is None:
            stored.revoked_at = datetime.now(UTC)
            await self._session.commit()

        if stored.jti == current_jti:
            # Читатель завершил сессию, из которой пришёл: это обычный выход,
            # и новую пару выдавать некому.
            await self._auth.logout_everywhere(user.id)
            return None
        return await self.reissue_alone(user, ctx)

    async def revoke_others(self, user: User, ctx: RequestContext) -> TokenPair:
        """Завершает все сессии, кроме текущей, и обновляет её пару."""
        return await self.reissue_alone(user, ctx)

    async def reissue_alone(self, user: User, ctx: RequestContext) -> TokenPair:
        """Гасит все сессии и выдаёт одну новую — ту, из которой пришёл запрос.

        «Все, кроме текущей» реализуется именно так — сначала все, потом
        выпуск новой. Иначе текущую пришлось бы обходить стороной и в отзыве
        refresh-токенов, и в счётчике версий, а счётчик один на аккаунт:
        обойти его для одной сессии нельзя, зато можно выдать ей новый токен
        уже с новым номером.
        """
        await self._auth.logout_everywhere(user.id)
        await self._session.refresh(user)
        return await self._auth.issue_pair(user, ctx)
