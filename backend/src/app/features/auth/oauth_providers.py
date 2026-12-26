"""Сторонние сервисы входа: кто они, куда вести читателя и как читать ответ.

Провайдер включается настройкой окружения, а не выкладкой кода: без
учётных данных он не показывается в интерфейсе и отвечает отказом на своих
маршрутах. Поэтому в прикладной логике нет ни одного `if provider == "vk"` —
различия провайдеров записаны полями описания, а обмен один на всех.

Каждый поход защищён PKCE (RFC 7636, метод S256). VK ID без него не работает
вовсе, Яндекс и Google его поддерживают, а сервер, который не знает этих
параметров, по RFC 6749 обязан их пропустить. PKCE закрывает то, чего не
закрывает `state`: перехваченный по дороге код авторизации без
`code_verifier`, который не покидал нашего сервера, обменять нельзя.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

import httpx
from pydantic import SecretStr

from app.core.config import settings
from app.core.errors import NotFoundError


class ProfileCall(StrEnum):
    """Как у провайдера спрашивают профиль по access-токену."""

    # GET с заголовком `Authorization: Bearer …` — Google, GitHub.
    BEARER = "bearer"
    # GET с заголовком `Authorization: OAuth …` — так требует Яндекс ID.
    OAUTH = "oauth"
    # POST формой `access_token` + `client_id` — VK ID.
    FORM = "form"


class EmailTrust(StrEnum):
    """Насколько почте из профиля можно верить как подтверждённой.

    От ответа зависит, станет ли адрес почтой нового аккаунта. Адрес, которого
    провайдер не проверял, — это строка, которую вписал кто угодно, и аккаунт,
    заведённый на чужой адрес, достался бы потом настоящему владельцу ящика
    вместе с чужой привязкой.
    """

    # Провайдер отдаёт только адрес, подтверждённый в его аккаунте (Яндекс),
    # или владелец решил считать его таким (VK ID, см. описание ниже).
    ACCOUNT = "account"
    # Подтверждение приходит отдельным полем профиля (Google: `email_verified`).
    CLAIM = "claim"
    # Подтверждения нет (VK ID, GitHub): адрес годится только как подсказка.
    NONE = "none"


@dataclass(frozen=True, slots=True)
class Provider:
    """Как разговаривать с одним сторонним сервисом."""

    key: str
    title: str
    authorize_url: str
    # Адрес обмена кода авторизации на токен доступа. Назван так, а не
    # `token_url`: это адрес, и статический анализ, ищущий зашитые секреты по
    # имени поля, не должен спотыкаться о безобидную строку.
    exchange_url: str
    profile_url: str
    scope: str
    # Поле профиля с неизменным идентификатором человека. Именно он, а не
    # почта: почту у провайдера меняют, и привязка по ней означала бы, что
    # чужой аккаунт достаётся тому, кто занял освободившийся адрес.
    subject_field: str
    email_field: str
    # Части имени: у VK ID имя и фамилия лежат порознь.
    name_fields: tuple[str, ...]
    profile_call: ProfileCall = ProfileCall.BEARER
    # Профиль вложен в ответ под этим ключом (VK ID: `{"user": {...}}`).
    profile_root: str | None = None
    email_trust: EmailTrust = EmailTrust.NONE
    # Имя настройки с ключом приложения, `oauth_<key>_<credential_name>`, —
    # оно же имя поля в запросе обмена: `client_secret` или `service_token`.
    credential_name: str = "client_secret"
    # Без секрета провайдер не включается. VK ID обходится PKCE.
    secret_required: bool = True
    # Возврат несёт `device_id`, и без него код не обменять (VK ID).
    device_bound: bool = False
    # Фирменная кнопка провайдера выдаёт не код, а access-токен прямо в
    # браузер (мгновенная авторизация Яндекс ID). Профиль по такому токену
    # читается, только если токен выдан нашему приложению: поле профиля с
    # идентификатором приложения сверяется с нашим `client_id`.
    owner_field: str | None = None
    # Фото профиля: поле со ссылкой (VK ID: `avatar`) или с идентификатором,
    # из которого ссылка собирается по шаблону (Яндекс: `default_avatar_id`).
    avatar_field: str | None = None
    avatar_template: str | None = None

    def credentials(self) -> tuple[str, SecretStr | None] | None:
        """Идентификатор и секрет приложения или None, если провайдер не настроен."""
        client_id = getattr(settings, f"oauth_{self.key}_client_id", None)
        secret = getattr(settings, f"oauth_{self.key}_{self.credential_name}", None)
        if not client_id or (self.secret_required and secret is None):
            return None
        return client_id, secret


PROVIDERS: Final[dict[str, Provider]] = {
    "google": Provider(
        key="google",
        title="Google",
        authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
        exchange_url="https://oauth2.googleapis.com/token",
        profile_url="https://openidconnect.googleapis.com/v1/userinfo",
        scope="openid email profile",
        subject_field="sub",
        email_field="email",
        name_fields=("name",),
        email_trust=EmailTrust.CLAIM,
        avatar_field="picture",
    ),
    # https://yandex.ru/dev/id/doc/ru/codes/code-url
    "yandex": Provider(
        key="yandex",
        title="Яндекс",
        authorize_url="https://oauth.yandex.ru/authorize",
        exchange_url="https://oauth.yandex.ru/token",
        profile_url="https://login.yandex.ru/info?format=json",
        # Права не перечисляются: токен получает те, что включены в
        # приложении Яндекса. Список в запросе пришлось бы держать равным
        # списку в кабинете Яндекса — право сверх включённых он отклоняет, и
        # «Доступ к портрету» в одном месте без другого ломал бы вход. Кнопка
        # мгновенной авторизации прав не передаёт вовсе — так оба пути равны.
        scope="",
        subject_field="id",
        email_field="default_email",
        name_fields=("real_name",),
        profile_call=ProfileCall.OAUTH,
        email_trust=EmailTrust.ACCOUNT,
        owner_field="client_id",
        # https://yandex.ru/dev/id/doc/ru/user-information#avatar-access
        avatar_field="default_avatar_id",
        avatar_template="https://avatars.yandex.net/get-yapic/{}/islands-200",
    ),
    # https://id.vk.com/about/business/go/docs/ru/vkid/latest/vk-id/connection/api-integration/api-description
    "vk": Provider(
        key="vk",
        title="VK ID",
        authorize_url="https://id.vk.ru/authorize",
        exchange_url="https://id.vk.ru/oauth2/auth",
        profile_url="https://id.vk.ru/oauth2/user_info",
        scope="vkid.personal_info email",
        subject_field="user_id",
        email_field="email",
        name_fields=("first_name", "last_name"),
        avatar_field="avatar",
        profile_call=ProfileCall.FORM,
        profile_root="user",
        # VK ID не сообщает, подтверждён ли адрес. Считать его подтверждённым —
        # решение владельца от 12.10.2026: быстрый вход не должен упираться в
        # код из письма. Цена — доверие к проверке почты на стороне VK: адрес
        # в профиле VK ID открывает аккаунт сайта с тем же адресом.
        email_trust=EmailTrust.ACCOUNT,
        credential_name="service_token",
        secret_required=False,
        device_bound=True,
    ),
    "github": Provider(
        key="github",
        title="GitHub",
        authorize_url="https://github.com/login/oauth/authorize",
        exchange_url="https://github.com/login/oauth/access_token",
        profile_url="https://api.github.com/user",
        scope="read:user user:email",
        subject_field="id",
        email_field="email",
        name_fields=("name",),
        avatar_field="avatar_url",
    ),
}


def enabled() -> list[Provider]:
    """Провайдеры, у которых есть учётные данные."""
    return [provider for provider in PROVIDERS.values() if provider.credentials() is not None]


def require(key: str) -> Provider:
    """Настроенный провайдер по ключу; иначе отказ."""
    provider = PROVIDERS.get(key)
    if provider is None or provider.credentials() is None:
        raise NotFoundError("Такой способ входа не подключён", code="oauth_provider_unknown")
    return provider


def title_of(key: str) -> str:
    """Название провайдера для писем и кабинета; неизвестный — своим ключом."""
    provider = PROVIDERS.get(key)
    return provider.title if provider is not None else key


def redirect_uri(provider: Provider) -> str:
    """Адрес возврата: он же зарегистрирован в приложении провайдера.

    Ведёт в API, а не на страницу фронтенда. Cookie сессии ставит тот же
    ответ, который делает переход, и код авторизации не попадает ни в
    разметку, ни в историю навигации браузера. VK ID прямо требует от этой
    страницы не содержать ни скриптов, ни встроенного содержимого — у
    ответа-перехода их нет по построению.
    """
    return f"{settings.site_url}{settings.api_prefix}/auth/oauth/{provider.key}/callback"


def authorize_url(provider: Provider, state: str, code_challenge: str) -> str:
    """Адрес, на который отправляется читатель."""
    credentials = provider.credentials()
    if credentials is None:  # pragma: no cover — проверено в `require`
        raise NotFoundError("Такой способ входа не подключён", code="oauth_provider_unknown")
    client_id, _ = credentials
    query = httpx.QueryParams(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri(provider),
            "response_type": "code",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            # Согласие спрашивается заново при каждом подключении: читатель
            # должен видеть, какие права он отдаёт, а не соглашаться однажды и
            # навсегда.
            "prompt": "consent",
        },
    )
    if provider.scope:
        query = query.set("scope", provider.scope)
    return f"{provider.authorize_url}?{query}"
