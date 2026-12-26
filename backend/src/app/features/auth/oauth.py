"""Вход через сторонние сервисы: обмен кода авторизации на профиль человека.

Описания провайдеров — в `oauth_providers`; здесь один общий обмен.

Проверяется не токен, а ответ сервиса. Google и VK ID выдают подписанный
`id_token`, и его разбор потребовал бы загрузки и кэширования ключей
провайдера; вместо этого мы обращаемся к его же эндпоинту профиля с
полученным access-токеном. Это запрос сервер-серверу по TLS: подделать его
ответ может только тот, кто уже подделал TLS до самого провайдера. По той же
причине здесь нет `nonce`: он защищает `id_token` от повторного предъявления,
а мы `id_token` не принимаем вовсе. Подмену кода по дороге закрывает PKCE.

Отказ сервиса — обычный исход, а не сбой: сеть, таймаут, неожиданный ответ
превращаются в доменную ошибку с кодом, по которому форма входа объяснит
читателю, что произошло. Падение здесь означало бы страницу ошибки API на
месте формы входа.
"""

from dataclasses import dataclass
from typing import Final

import httpx
from pydantic import SecretStr

from app.core.errors import AuthenticationError, NotFoundError
from app.core.logging import get_logger
from app.features.auth.oauth_providers import EmailTrust, ProfileCall, Provider, redirect_uri

log = get_logger(__name__)

# Сколько ждём стороннего сервиса. Читатель стоит на редиректе и смотрит на
# белый экран, поэтому потолок жёсткий: лучше внятный отказ, чем полминуты
# ожидания и тот же отказ.
_TIMEOUT: Final = httpx.Timeout(8.0, connect=3.0)
# Длина кода ошибки провайдера в журнале: значение пришло снаружи.
_ERROR_CODE_MAX: Final = 64


@dataclass(frozen=True, slots=True)
class ExternalProfile:
    """Человек глазами стороннего сервиса."""

    provider: str
    subject: str
    email: str | None
    display_name: str | None
    # Подтвердил ли провайдер, что адрес принадлежит этому человеку.
    email_verified: bool = False
    # Фото профиля у провайдера; на сайт его забирает фоновая задача.
    avatar_url: str | None = None


@dataclass(frozen=True, slots=True)
class Grant:
    """Всё, что вернулось с читателем и сохранилось в начале похода."""

    code: str
    state: str
    code_verifier: str
    # Идентификатор устройства VK ID; другим провайдерам не нужен.
    device_id: str | None = None


async def exchange(provider: Provider, grant: Grant) -> ExternalProfile:
    """Меняет код авторизации на профиль человека у провайдера."""
    credentials = provider.credentials()
    if credentials is None:  # pragma: no cover — проверено в `require`
        raise NotFoundError("Такой способ входа не подключён", code="oauth_provider_unknown")
    client_id, secret = credentials
    if provider.device_bound and not grant.device_id:
        raise AuthenticationError("Сервис не вернул код", code="oauth_no_code")

    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            tokens = await _post_token(client, provider, client_id, secret, grant)
            profile = await _get_profile(client, provider, client_id, tokens)
    except (httpx.HTTPError, ValueError) as failure:
        # ValueError — ответ не JSON. Подробности остаются в журнале.
        log.warning("oauth_unavailable", provider=provider.key, error=type(failure).__name__)
        raise AuthenticationError("Сервис не ответил", code="oauth_unavailable") from failure
    return _read_profile(provider, profile, tokens)


async def profile_from_token(provider: Provider, access_token: str) -> ExternalProfile:
    """Профиль по access-токену, который фирменная кнопка отдала браузеру.

    Токен пришёл от браузера, а не от провайдера, и мог быть выдан любому
    другому приложению: чужой сайт, получивший токен своего читателя, иначе
    входил бы им к нам от его имени. Поэтому профиль принимается, только
    если провайдер называет владельцем токена наше приложение.
    """
    credentials = provider.credentials()
    if credentials is None or provider.owner_field is None:
        raise NotFoundError("Такой способ входа не подключён", code="oauth_provider_unknown")
    client_id, _ = credentials
    tokens: dict[str, object] = {"access_token": access_token}
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            profile = await _get_profile(client, provider, client_id, tokens)
    except (httpx.HTTPError, ValueError) as failure:
        log.warning("oauth_unavailable", provider=provider.key, error=type(failure).__name__)
        raise AuthenticationError("Сервис не ответил", code="oauth_unavailable") from failure
    if str(profile.get(provider.owner_field) or "") != client_id:
        log.warning("oauth_foreign_token", provider=provider.key)
        raise AuthenticationError("Сервис ответил неожиданным образом", code="oauth_bad_profile")
    return _read_profile(provider, profile, tokens)


def _read_profile(
    provider: Provider,
    profile: dict[str, object],
    tokens: dict[str, object],
) -> ExternalProfile:
    """Достаёт из профиля субъекта, почту и имя."""
    subject = profile.get(provider.subject_field)
    if subject is None or str(subject) == "":
        raise AuthenticationError("Сервис не назвал, кто вы", code="oauth_no_subject")
    # VK ID называет человека и в ответе с токеном. Расхождение значит, что
    # профиль прочитан не по тому токену, — входить по такому ответу нельзя.
    token_subject = tokens.get("user_id")
    if token_subject is not None and str(token_subject) != str(subject):
        raise AuthenticationError("Сервис ответил неожиданным образом", code="oauth_bad_profile")

    raw_email = profile.get(provider.email_field)
    email = str(raw_email).strip().lower() if raw_email else None
    parts = [str(profile[name]).strip() for name in provider.name_fields if profile.get(name)]
    return ExternalProfile(
        provider=provider.key,
        subject=str(subject),
        email=email or None,
        display_name=" ".join(part for part in parts if part) or None,
        email_verified=email is not None and _email_verified(provider, profile),
        avatar_url=_avatar_of(provider, profile),
    )


def _avatar_of(provider: Provider, profile: dict[str, object]) -> str | None:
    """Ссылка на фото профиля; пустой портрет у Яндекса — не фото."""
    raw = profile.get(provider.avatar_field) if provider.avatar_field else None
    if not raw or profile.get("is_avatar_empty") is True:
        return None
    return provider.avatar_template.format(raw) if provider.avatar_template else str(raw)


def _email_verified(provider: Provider, profile: dict[str, object]) -> bool:
    """Подтвердил ли провайдер адрес из профиля."""
    if provider.email_trust is EmailTrust.ACCOUNT:
        return True
    if provider.email_trust is EmailTrust.CLAIM:
        return profile.get("email_verified") is True
    return False


async def _post_token(
    client: httpx.AsyncClient,
    provider: Provider,
    client_id: str,
    secret: SecretStr | None,
    grant: Grant,
) -> dict[str, object]:
    """Обменивает код на ответ с access-токеном провайдера."""
    data = {
        "grant_type": "authorization_code",
        "code": grant.code,
        "client_id": client_id,
        "redirect_uri": redirect_uri(provider),
        "code_verifier": grant.code_verifier,
    }
    if provider.device_bound and grant.device_id:
        data |= {"device_id": grant.device_id, "state": grant.state}
    if secret is not None:
        # Имя поля и есть имя настройки: `client_secret` или `service_token`.
        data[provider.credential_name] = secret.get_secret_value()

    response = await client.post(
        provider.exchange_url,
        data=data,
        headers={"Accept": "application/json"},
    )
    body = response.json()
    if response.status_code != httpx.codes.OK or not isinstance(body, dict):
        _log_refusal(provider, "oauth_token_failed", response.status_code, body)
        raise AuthenticationError("Сервис отказал в подтверждении", code="oauth_token_failed")
    if not body.get("access_token"):
        _log_refusal(provider, "oauth_token_failed", response.status_code, body)
        raise AuthenticationError("Сервис отказал в подтверждении", code="oauth_token_failed")
    # VK ID возвращает `state` и в ответе на обмен; чужой — повод не верить.
    returned_state = body.get("state")
    if returned_state is not None and returned_state != grant.state:
        raise AuthenticationError("Начните вход заново", code="oauth_state_mismatch")
    return body


async def _get_profile(
    client: httpx.AsyncClient,
    provider: Provider,
    client_id: str,
    tokens: dict[str, object],
) -> dict[str, object]:
    """Читает профиль человека у провайдера по его же токену."""
    token = str(tokens["access_token"])
    if provider.profile_call is ProfileCall.FORM:
        response = await client.post(
            provider.profile_url,
            data={"access_token": token, "client_id": client_id},
            headers={"Accept": "application/json"},
        )
    else:
        scheme = "OAuth" if provider.profile_call is ProfileCall.OAUTH else "Bearer"
        response = await client.get(
            provider.profile_url,
            headers={"Authorization": f"{scheme} {token}", "Accept": "application/json"},
        )
    body = response.json()
    if response.status_code != httpx.codes.OK or not isinstance(body, dict) or "error" in body:
        _log_refusal(provider, "oauth_profile_failed", response.status_code, body)
        raise AuthenticationError("Не удалось прочитать профиль", code="oauth_profile_failed")
    profile = body.get(provider.profile_root) if provider.profile_root else body
    if not isinstance(profile, dict):
        raise AuthenticationError("Сервис ответил неожиданным образом", code="oauth_bad_profile")
    return profile


def _log_refusal(provider: Provider, event: str, status: int, body: object) -> None:
    """Пишет в журнал отказ провайдера — код ошибки, но не её текст.

    Описание ошибки у некоторых провайдеров повторяет параметры запроса, и в
    журнале ему не место.
    """
    error = body.get("error") if isinstance(body, dict) else None
    log.warning(
        event,
        provider=provider.key,
        status=status,
        error=str(error)[:_ERROR_CODE_MAX] if error is not None else None,
    )
