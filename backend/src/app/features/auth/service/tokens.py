"""Жизнь сессии: ротация refresh-токена и выход с одного и со всех устройств."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update

from app.core.errors import AuthenticationError
from app.core.logging import get_logger
from app.core.security import TokenType, decode_token
from app.features.auth.models import RefreshToken
from app.features.auth.schemas import TokenPair
from app.features.auth.service.base import AuthServiceBase
from app.features.users.models import User
from app.shared.context import RequestContext

log = get_logger(__name__)


class AuthTokens(AuthServiceBase):
    """Обновляет пару и отзывает сессии."""

    async def refresh(self, refresh_token: str, ctx: RequestContext) -> TokenPair:
        """Ротация refresh-токена: старый отзывается, выдаётся новая пара.

        Предъявление уже отозванного токена — не рядовая ошибка. Законный
        клиент после ротации хранит только новый; старый остаётся лишь у того,
        кто снял его копию. Поэтому повторное предъявление гасит **все** сессии
        пользователя разом: иначе выигрывает тот, кто обновится первым, а
        владелец аккаунта видит обычный выход по истечении срока.
        """
        payload = decode_token(refresh_token, TokenType.REFRESH)
        stored = await self._session.scalar(
            select(RefreshToken).where(RefreshToken.jti == payload["jti"]),
        )
        now = datetime.now(UTC)
        if stored is None:
            raise AuthenticationError("Сессия недействительна", code="refresh_revoked")
        if stored.revoked_at is not None:
            log.warning("refresh_token_reuse", user_id=str(stored.user_id))
            await self.logout_everywhere(stored.user_id)
            raise AuthenticationError("Сессия недействительна", code="refresh_reused")
        if not stored.is_usable(now):
            raise AuthenticationError("Сессия недействительна", code="refresh_revoked")

        user = await self._session.get(User, stored.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("Аккаунт отключён", code="account_disabled")

        stored.revoked_at = now
        return await self.issue_pair(user, ctx)

    async def logout(self, refresh_token: str) -> None:
        """Отзывает конкретную сессию."""
        try:
            payload = decode_token(refresh_token, TokenType.REFRESH)
        except AuthenticationError:
            return
        stored = await self._session.scalar(
            select(RefreshToken).where(RefreshToken.jti == payload["jti"]),
        )
        if stored is not None and stored.revoked_at is None:
            stored.revoked_at = datetime.now(UTC)
            await self._session.commit()

    async def logout_everywhere(self, user_id: UUID) -> int:
        """Отзывает все активные сессии пользователя.

        Вместе с refresh-токенами увеличивается версия сессий: без неё
        выданный ранее access-токен продолжал работать до истечения срока, и
        «выход со всех устройств» на четверть часа оставлял чужую вкладку
        внутри аккаунта.
        """
        now = datetime.now(UTC)
        revoked = (
            await self._session.scalars(
                update(RefreshToken)
                .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=now)
                .returning(RefreshToken.id),
            )
        ).all()
        await self._session.execute(
            update(User).where(User.id == user_id).values(token_version=User.token_version + 1),
        )
        await self._session.commit()
        return len(revoked)
