"""Регистрация, вход и ротация токенов.

`AuthService` собран из подфич, у каждой свой модуль: регистрация
(`registration`), вход паролем и кодом (`signin`), жизнь сессии (`tokens`).
Смена пароля живёт здесь: она выдаёт новую пару через сервис сессий,
которому нужен сам `AuthService`. Извещения об аккаунте — `notices`.
"""

import secrets

from app.core.errors import AuthenticationError
from app.core.logging import get_logger
from app.core.mail import deliver
from app.core.security import hash_password, verify_and_update, waste_password_time
from app.features.auth.schemas import TokenPair
from app.features.auth.service.notices import notify_security
from app.features.auth.service.signin import AuthSignIn
from app.features.auth.service.tokens import AuthTokens
from app.features.auth.sessions import SessionService
from app.features.users.emails import password_changed_letter
from app.features.users.models import User
from app.shared.context import RequestContext

log = get_logger(__name__)


class AuthService(AuthSignIn, AuthTokens):
    """Единственное место, где выпускаются и отзываются токены."""

    async def change_password(
        self,
        user: User,
        current: str | None,
        new: str,
        ctx: RequestContext,
    ) -> TokenPair:
        """Меняет пароль, обрывает все прочие сессии и оставляет текущую живой.

        Прежде метод гасил и текущую сессию тоже: счётчик версий обесценивает
        все выданные токены разом, включая тот, которым читатель только что
        нажал «сохранить». С точки зрения браузера это выглядело как молчаливый
        выход в никуда. Теперь взамен погашенной пары сразу выдаётся новая — на
        всех остальных устройствах вход при этом кончается мгновенно.

        Аккаунт без пароля заводит его здесь же: у читателя, вошедшего ссылкой
        из письма, пароля нет вовсе, и «сменить» ему нечего. Текущий пароль в
        этом случае не спрашивается — подтверждением служит живая сессия,
        полученная по коду с его собственного адреса.
        """
        if user.password_hash is not None:
            if not current:
                raise AuthenticationError(
                    "Введите текущий пароль",
                    code="password_required",
                )
            valid, _ = await verify_and_update(current, user.password_hash)
            if not valid:
                raise AuthenticationError("Текущий пароль неверен", code="bad_password")
        elif current:
            # Пароля нет — сверять нечего, но мгновенный ответ рассказал бы об
            # этом любому, кто дошёл до ручки с чужим токеном.
            await waste_password_time()

        user.password_hash = await hash_password(new)
        await self._session.commit()
        pair = await SessionService(self._session, self).reissue_alone(user, ctx)

        letter = password_changed_letter(user.locale)
        await deliver(
            to=user.email,
            subject=letter.subject,
            text=letter.text,
            html=letter.html,
        )
        await notify_security(self._session, user, "Пароль изменён, остальные сессии завершены")
        log.info("password_changed", user_id=str(user.id))
        return pair

    @staticmethod
    def new_anonymous_id() -> str:
        """Идентификатор гостя для склейки поведения до регистрации."""
        return secrets.token_urlsafe(24)
