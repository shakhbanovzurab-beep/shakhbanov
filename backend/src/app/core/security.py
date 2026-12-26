"""Хеширование паролей и выпуск JWT.

Хеширование вынесено в пул потоков. Argon2id по построению дорог: рекомендуемые
параметры pwdlib стоят десятков мегабайт памяти и около ста миллисекунд
процессорного времени на одну проверку. Вызванный прямо из корутины, он
останавливает весь событийный цикл воркера на это время — то есть один вход
задерживает все остальные запросы, которые обслуживает тот же процесс. На
неаутентифицированном эндпоинте это самый дешёвый способ положить сервис,
поэтому блокирующая работа уходит с горячего пути в поток.
"""

import secrets
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any, Final
from uuid import UUID, uuid4

import anyio.to_thread
import jwt
from pwdlib import PasswordHash

from app.core.config import settings
from app.core.errors import AuthenticationError

_ALGORITHM: Final = "HS256"
_password_hash = PasswordHash.recommended()

# Имя утверждения с версией сессий пользователя. Access-токен не хранится на
# сервере, поэтому отозвать его нечем: до `exp` он остаётся действительным. С
# версией отзыв становится возможен — смена пароля и выход со всех устройств
# увеличивают счётчик в строке пользователя, и все ранее выданные токены
# перестают совпадать с ним на первой же проверке.
TOKEN_VERSION_CLAIM: Final = "ver"  # noqa: S105 — имя утверждения JWT, не секрет


class TokenType(StrEnum):
    """Назначение токена; смешивать типы между эндпоинтами нельзя."""

    ACCESS = "access"
    REFRESH = "refresh"
    # Первый шаг входа пройден, второй фактор ещё нет. Живёт минуты: он
    # подтверждает только то, что пароль или код из письма уже проверены.
    MFA_CHALLENGE = "mfa_challenge"
    # Отписка от дайджеста одним нажатием. Живёт долго намеренно: письмо
    # находят в ящике спустя месяцы, и ссылка «отписаться», отвечающая
    # «срок истёк», — это причина нажать «спам» вместо неё.
    UNSUBSCRIBE = "unsubscribe"
    # Поход к стороннему сервису: провайдер, намерение, `state` и
    # `code_verifier` между уходом читателя и его возвращением. Подписан,
    # потому что лежит у читателя в cookie, а решения по нему принимает сервер.
    OAUTH_FLOW = "oauth_flow"
    # Профиль сервиса ждёт привязки к аккаунту с той же почтой, пока читатель
    # не введёт код из письма на этот адрес.
    OAUTH_LINK = "oauth_link"
    # Профиль нового читателя ждёт согласий: аккаунт заводится только после
    # галочки «согласен на обработку данных», а не по одному входу в сервис.
    OAUTH_SIGNUP = "oauth_signup"


def new_numeric_code(length: int) -> str:
    """Числовой код подтверждения из криптостойкого источника.

    Живёт здесь, а не в слайсе входа: такой код нужен и подтверждению адреса,
    и удалению аккаунта, а второй генератор рано или поздно завели бы через
    `random` — тот воспроизводим по времени запуска.
    """
    return "".join(secrets.choice("0123456789") for _ in range(length))


def hash_password_sync(raw: str) -> str:
    """Хеширует пароль argon2id. Блокирующая операция — только для потока."""
    return _password_hash.hash(raw)


def verify_password_sync(raw: str, hashed: str) -> bool:
    """Проверяет пароль в постоянном времени. Блокирующая операция."""
    return _password_hash.verify(raw, hashed)


def verify_and_update_sync(raw: str, hashed: str) -> tuple[bool, str | None]:
    """Проверяет пароль и обновляет хеш при устаревших параметрах."""
    return _password_hash.verify_and_update(raw, hashed)


async def hash_password(raw: str) -> str:
    """Хеширует пароль argon2id, не занимая событийный цикл."""
    return await anyio.to_thread.run_sync(hash_password_sync, raw)


async def verify_password(raw: str, hashed: str) -> bool:
    """Проверяет пароль в постоянном времени, не занимая событийный цикл."""
    return await anyio.to_thread.run_sync(verify_password_sync, raw, hashed)


async def verify_and_update(raw: str, hashed: str) -> tuple[bool, str | None]:
    """Проверяет пароль и, если параметры хеша устарели, возвращает новый хеш."""
    return await anyio.to_thread.run_sync(verify_and_update_sync, raw, hashed)


# Хеш заведомо недостижимого пароля. Нужен, чтобы вход по несуществующему
# адресу стоил ровно столько же, сколько вход по существующему: без него
# отсутствующий аккаунт отвечает мгновенно, а найденный — через сотню
# миллисекунд, и эта разница перечисляет зарегистрированные адреса.
_DUMMY_HASH: Final = hash_password_sync("x" * 24)


async def waste_password_time() -> None:
    """Тратит столько же времени, сколько настоящая проверка пароля.

    Вызывается на ветке «пользователь не найден», чтобы ответ занимал то же
    время, что и ветка с неверным паролем.
    """
    await verify_password("mismatch-by-construction", _DUMMY_HASH)


# Пять минут на ввод шести цифр: больше не нужно даже тому, кто ищет телефон.
MFA_CHALLENGE_TTL_SECONDS: Final = 5 * 60

# Год: столько живёт ссылка «отписаться» в письме.
_UNSUBSCRIBE_TTL_SECONDS: Final = 365 * 24 * 60 * 60

# Полчаса. Виджет VK ID получает `state` и отпечаток PKCE в момент открытия
# формы, а не нажатия кнопки: читатель, задумавшийся над формой на четверть
# часа, иначе получал бы «время входа истекло» на первом же нажатии. Сам код
# авторизации всё равно живёт у провайдеров десять минут.
OAUTH_FLOW_TTL_SECONDS: Final = 30 * 60

_TTL_BY_TYPE: Final[dict[TokenType, int]] = {
    TokenType.ACCESS: settings.access_token_ttl_seconds,
    TokenType.REFRESH: settings.refresh_token_ttl_seconds,
    TokenType.UNSUBSCRIBE: _UNSUBSCRIBE_TTL_SECONDS,
    TokenType.MFA_CHALLENGE: MFA_CHALLENGE_TTL_SECONDS,
    TokenType.OAUTH_FLOW: OAUTH_FLOW_TTL_SECONDS,
    # Ожидание привязки живёт столько же, сколько код в письме: позже ввести
    # его всё равно нельзя.
    TokenType.OAUTH_LINK: settings.login_code_ttl_seconds,
    TokenType.OAUTH_SIGNUP: settings.login_code_ttl_seconds,
}


def create_token(
    subject: UUID | str,
    token_type: TokenType,
    *,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    """Выпускает подписанный JWT с временем жизни по типу токена."""
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "typ": token_type.value,
        "jti": str(uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=_TTL_BY_TYPE[token_type])).timestamp()),
        "iss": settings.site_url,
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.secret_key.get_secret_value(), algorithm=_ALGORITHM)


def decode_token(token: str, expected_type: TokenType) -> dict[str, Any]:
    """Проверяет подпись, срок и тип токена; иначе поднимает ошибку аутентификации."""
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[_ALGORITHM],
            issuer=settings.site_url,
            options={"require": ["exp", "sub", "typ", "jti"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Срок действия токена истёк", code="token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Некорректный токен", code="token_invalid") from exc

    if payload.get("typ") != expected_type.value:
        raise AuthenticationError("Токен другого назначения", code="token_wrong_type")
    return payload
