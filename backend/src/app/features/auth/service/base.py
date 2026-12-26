"""Основа сервиса входа: сессия, коды из письма, поиск по почте и выпуск пары токенов."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import TOKEN_VERSION_CLAIM, TokenType, create_token, decode_token
from app.features.auth.codes import LoginCodes
from app.features.auth.models import RefreshToken
from app.features.auth.schemas import TokenPair
from app.features.users.models import User
from app.features.users.schemas import UserRead
from app.shared.context import RequestContext


class AuthServiceBase:
    """Сессия запроса и то, на чём стоят все способы войти."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        # Коды из письма живут своим модулем: они служат не только входу, и
        # держать их выпуск здесь значило бы тянуть в сервис входа
        # подтверждение адреса и удаление аккаунта.
        self._codes = LoginCodes(session)

    async def _find_by_email(self, email: str) -> User | None:
        """Ищет пользователя по почте без учёта регистра.

        Предикат совпадает с уникальным индексом `ix_users_email_lower`, и
        только благодаря этому запрос идёт по индексу: раньше индекс стоял на
        самом столбце, а искали по `lower(email)` — на каждый вход приходился
        последовательный просмотр всей таблицы пользователей.
        """
        stmt = select(User).where(func.lower(User.email) == email.strip().lower())
        user: User | None = await self._session.scalar(stmt)
        return user

    async def issue_pair(self, user: User, ctx: RequestContext) -> TokenPair:
        """Выпускает access и refresh, регистрируя сессию в БД.

        Публичный намеренно: сервис сессий выдаёт новую пару взамен погашенных,
        а второй выпуск токенов рядом с этим означал бы два разных набора
        утверждений в токене одного и того же аккаунта.
        """
        access = create_token(
            user.id,
            TokenType.ACCESS,
            extra_claims={
                "role": user.role.value,
                TOKEN_VERSION_CLAIM: user.token_version,
            },
        )
        refresh = create_token(user.id, TokenType.REFRESH)
        payload = decode_token(refresh, TokenType.REFRESH)

        self._session.add(
            RefreshToken(
                user_id=user.id,
                jti=payload["jti"],
                expires_at=datetime.fromtimestamp(payload["exp"], tz=UTC),
                user_agent=ctx.user_agent,
                ip_address=ctx.ip_address,
            ),
        )
        user.last_seen_at = datetime.now(UTC)
        await self._session.commit()
        await self._session.refresh(user)

        return TokenPair(
            access_token=access,
            refresh_token=refresh,
            expires_in=settings.access_token_ttl_seconds,
            user=UserRead.model_validate(user),
        )
