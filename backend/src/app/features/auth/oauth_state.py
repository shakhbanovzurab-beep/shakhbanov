"""Поход к стороннему сервису: что запомнить до ухода читателя и сверить после.

Запоминается в httpOnly-cookie, подписанной ключом сайта, и только в ней.
`state` — не формальность: без него любой сайт может подсунуть читателю свой
код авторизации и привязать его аккаунт у нас к своему аккаунту у
провайдера. Метка сверяется с той, что лежит в браузере, начавшем поход, —
чужая страница до httpOnly-cookie не дотянется, а подпись не даст собрать
cookie руками.

Там же лежит `code_verifier` PKCE. Он не покидает связки «наш сервер —
браузер читателя»: провайдер видит только его отпечаток, пока не придёт
время обмена.

Cookie видна только маршрутам входа через сервисы: остальному сайту она не
нужна, и чем меньше запросов её несут, тем меньше мест, где она утечёт.
"""

import base64
import hashlib
import re
import secrets
from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID

from fastapi import Request, Response

from app.core.config import settings
from app.core.errors import AuthenticationError
from app.core.security import OAUTH_FLOW_TTL_SECONDS, TokenType, create_token, decode_token
from app.features.auth.cookies import (
    OAUTH_COOKIE,
    OAUTH_LINK_COOKIE,
    OAUTH_PATH,
    OAUTH_SIGNUP_COOKIE,
)
from app.features.auth.oauth import ExternalProfile

# Тридцать два байта дают 43 знака base64url: VK ID требует от `state` не
# меньше 32 знаков из того же алфавита.
_STATE_BYTES: Final = 32
# Сорок восемь байт — 64 знака; RFC 7636 и VK ID требуют от 43 до 128.
_VERIFIER_BYTES: Final = 48
# Адрес возврата — только путь на этом сайте. `//host` и `/\host` браузер
# понимает как другой сайт, и такой адрес сделал бы из входа открытый
# редирект.
_NEXT_PATTERN: Final = re.compile(r"^/(?![/\\])[^\s\\]{0,511}$")


class Intent(StrEnum):
    """Зачем читатель ушёл к провайдеру."""

    SIGN_IN = "sign_in"
    LINK = "link"


@dataclass(frozen=True, slots=True)
class OAuthFlow:
    """Один поход к провайдеру."""

    provider: str
    intent: Intent
    state: str
    code_verifier: str
    # Кому подключается сервис. Сверяется на возврате: за время похода в
    # браузере мог смениться вошедший, и привязка не должна достаться ему.
    user_id: UUID | None
    next_path: str | None

    @classmethod
    def begin(cls, provider: str, viewer: UUID | None, next_path: str | None) -> "OAuthFlow":
        """Новый поход: свежие `state` и `code_verifier`."""
        return cls(
            provider=provider,
            intent=Intent.LINK if viewer is not None else Intent.SIGN_IN,
            state=secrets.token_urlsafe(_STATE_BYTES),
            code_verifier=secrets.token_urlsafe(_VERIFIER_BYTES),
            user_id=viewer,
            next_path=safe_next(next_path),
        )

    def code_challenge(self) -> str:
        """Отпечаток `code_verifier` по методу S256 (RFC 7636, §4.2)."""
        digest = hashlib.sha256(self.code_verifier.encode("ascii")).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


@dataclass(frozen=True, slots=True)
class PendingLink:
    """Профиль сервиса, который ждёт кода из письма на почту аккаунта."""

    user_id: UUID
    provider: str
    subject: str
    email: str | None


def safe_next(raw: str | None) -> str | None:
    """Адрес возврата, если это путь на этом сайте; иначе ничего."""
    if raw is None or not _NEXT_PATTERN.match(raw):
        return None
    return raw


def _set(response: Response, name: str, value: str, max_age: int) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        httponly=True,
        secure=settings.is_production,
        # Lax, а не Strict: возврат от провайдера — переход верхнего уровня с
        # чужого сайта, и Strict-cookie на нём браузер бы не отправил.
        samesite="lax",
        path=OAUTH_PATH,
    )


def set_flow_cookie(response: Response, flow: OAuthFlow) -> None:
    """Запоминает поход на время перехода туда и обратно."""
    token = create_token(
        flow.provider,
        TokenType.OAUTH_FLOW,
        extra_claims={
            "int": flow.intent.value,
            "st": flow.state,
            "cv": flow.code_verifier,
            "uid": str(flow.user_id) if flow.user_id is not None else None,
            "nxt": flow.next_path,
        },
    )
    _set(response, OAUTH_COOKIE, token, OAUTH_FLOW_TTL_SECONDS)


def consume_flow_cookie(
    request: Request,
    response: Response,
    provider: str,
    state: str | None,
) -> OAuthFlow:
    """Сверяет возврат от провайдера с началом похода и гасит cookie.

    Сверяются оба: и провайдер, и метка. Совпадение только метки позволило бы
    подменить провайдера на полпути, а совпадение только провайдера — весь
    смысл `state` отменяет. Cookie гасится до сверки: поход одноразовый, и
    неудачная попытка не должна оставлять метку для следующей.
    """
    raw = request.cookies.get(OAUTH_COOKIE)
    response.delete_cookie(OAUTH_COOKIE, path=OAUTH_PATH)
    if not raw:
        raise AuthenticationError("Начните вход заново", code="oauth_state_missing")
    try:
        claims = decode_token(raw, TokenType.OAUTH_FLOW)
    except AuthenticationError as failure:
        raise AuthenticationError("Начните вход заново", code="oauth_state_missing") from failure
    expected = str(claims.get("st") or "")
    if claims["sub"] != provider or not expected:
        raise AuthenticationError("Начните вход заново", code="oauth_state_missing")
    if not state or not secrets.compare_digest(expected, state):
        raise AuthenticationError("Начните вход заново", code="oauth_state_mismatch")
    uid = claims.get("uid")
    return OAuthFlow(
        provider=provider,
        intent=Intent(str(claims.get("int"))),
        state=expected,
        code_verifier=str(claims["cv"]),
        user_id=UUID(uid) if uid else None,
        next_path=safe_next(claims.get("nxt")),
    )


def drop_flow_cookie(response: Response) -> None:
    """Гасит cookie похода — на отказе провайдера и после входа."""
    response.delete_cookie(OAUTH_COOKIE, path=OAUTH_PATH)


def set_link_cookie(response: Response, pending: PendingLink) -> None:
    """Запоминает профиль, ждущий кода из письма, в браузере, начавшем вход.

    Только в нём: код из письма, введённый в другом браузере, привязки не
    сделает. Иначе письмо «подтвердите подключение», вызванное чужим
    профилем с вашим адресом, превращалось бы в способ уговорить вас
    продиктовать код.
    """
    token = create_token(
        pending.user_id,
        TokenType.OAUTH_LINK,
        extra_claims={"prv": pending.provider, "ext": pending.subject, "eml": pending.email},
    )
    _set(response, OAUTH_LINK_COOKIE, token, settings.login_code_ttl_seconds)


def read_link_cookie(request: Request) -> PendingLink:
    """Профиль, ждущий привязки; иначе отказ."""
    raw = request.cookies.get(OAUTH_LINK_COOKIE)
    if not raw:
        raise AuthenticationError("Начните вход заново", code="oauth_link_missing")
    try:
        claims = decode_token(raw, TokenType.OAUTH_LINK)
    except AuthenticationError as failure:
        raise AuthenticationError("Начните вход заново", code="oauth_link_missing") from failure
    return PendingLink(
        user_id=UUID(claims["sub"]),
        provider=str(claims["prv"]),
        subject=str(claims["ext"]),
        email=claims.get("eml"),
    )


def drop_link_cookie(response: Response) -> None:
    """Гасит ожидание привязки."""
    response.delete_cookie(OAUTH_LINK_COOKIE, path=OAUTH_PATH)


def set_signup_cookie(response: Response, profile: ExternalProfile) -> None:
    """Запоминает профиль нового читателя, пока он ставит галочки согласий.

    Аккаунт до согласия не заводится: обработка данных начинается с
    галочки, а не с нажатия фирменной кнопки. Профиль ждёт в подписанной
    cookie браузера, вернувшегося от провайдера, — подменить его запросом
    нельзя, а в базе до согласия не остаётся ничего.
    """
    token = create_token(
        profile.provider,
        TokenType.OAUTH_SIGNUP,
        extra_claims={
            "ext": profile.subject,
            "eml": profile.email,
            "evf": profile.email_verified,
            "nam": profile.display_name,
            "ava": profile.avatar_url,
        },
    )
    _set(response, OAUTH_SIGNUP_COOKIE, token, settings.login_code_ttl_seconds)


def read_signup_cookie(request: Request) -> ExternalProfile:
    """Профиль, ждущий согласий; иначе отказ."""
    raw = request.cookies.get(OAUTH_SIGNUP_COOKIE)
    if not raw:
        raise AuthenticationError("Начните вход заново", code="oauth_signup_missing")
    try:
        claims = decode_token(raw, TokenType.OAUTH_SIGNUP)
    except AuthenticationError as failure:
        raise AuthenticationError("Начните вход заново", code="oauth_signup_missing") from failure
    return ExternalProfile(
        provider=str(claims["sub"]),
        subject=str(claims["ext"]),
        email=claims.get("eml"),
        display_name=claims.get("nam"),
        email_verified=claims.get("evf") is True,
        avatar_url=claims.get("ava"),
    )


def drop_signup_cookie(response: Response) -> None:
    """Гасит ожидание согласий."""
    response.delete_cookie(OAUTH_SIGNUP_COOKIE, path=OAUTH_PATH)
