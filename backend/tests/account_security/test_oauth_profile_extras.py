"""Что приносит вход через Яндекс и VK ID сверх самого входа.

Фото профиля становится аватаром — но только с доменов провайдеров, только
картинкой разрешённого типа и только если своего аватара у читателя нет.
Удаление аккаунта у такого читателя подтверждается одной своей почтой
(решение владельца): кода из письма он может не получить никогда.
"""

from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.auth import jobs, oauth, oauth_avatar, oauth_providers
from app.features.auth.oauth import ExternalProfile, Grant
from app.features.auth.oauth_service import OAuthService
from app.models import User
from tests.account_security.conftest import API, AUTH
from tests.conftest import as_user

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def serve(monkeypatch: pytest.MonkeyPatch, handler: Any) -> None:
    """Направляет запросы за фото в обработчик."""
    original = httpx.AsyncClient

    def patched(**kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = httpx.MockTransport(handler)
        return original(**kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", patched)


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        ("https://avatars.yandex.net/get-yapic/1/islands-200", True),
        ("https://sun9-80.userapi.com/s/v1/ig2/a.jpg", True),
        ("http://avatars.yandex.net/get-yapic/1/islands-200", False),
        ("https://evil.example/avatar.png", False),
        ("https://userapi.com.evil.example/a.png", False),
        ("https://169.254.169.254/latest/meta-data", False),
    ],
)
def test_photos_come_only_from_the_providers_over_https(url: str, allowed: bool) -> None:
    """Чужой адрес из чужого ответа — не повод ходить куда угодно."""
    assert oauth_avatar.trusted(url) is allowed


def test_yandex_and_vk_profiles_carry_the_photo() -> None:
    """Яндекс отдаёт идентификатор портрета, VK ID — ссылку."""
    yandex = oauth_providers.PROVIDERS["yandex"]
    vk = oauth_providers.PROVIDERS["vk"]

    with_photo = oauth._read_profile(yandex, {"id": "1", "default_avatar_id": "42/abc"}, {})
    no_photo = oauth._read_profile(
        yandex,
        {"id": "1", "default_avatar_id": "0/0-0", "is_avatar_empty": True},
        {},
    )
    vk_photo = oauth._read_profile(
        vk, {"user_id": "7", "avatar": "https://sun9-1.userapi.com/a"}, {}
    )

    assert with_photo.avatar_url == "https://avatars.yandex.net/get-yapic/42/abc/islands-200"
    assert no_photo.avatar_url is None
    assert vk_photo.avatar_url == "https://sun9-1.userapi.com/a"


def test_yandex_asks_for_the_rights_enabled_in_its_application(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Список прав в запросе разошёлся бы с кабинетом Яндекса и сломал вход."""
    monkeypatch.setattr(settings, "oauth_yandex_client_id", "ya")
    monkeypatch.setattr(settings, "oauth_yandex_client_secret", settings.secret_key)
    provider = oauth_providers.require("yandex")

    url = httpx.URL(oauth_providers.authorize_url(provider, "s", "c"))

    assert "scope" not in url.params


async def test_the_photo_becomes_the_avatar_of_an_empty_profile(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    member: User,
) -> None:
    """Фото кладётся тем же путём, что ручной аватар, — и только в пустой профиль."""
    uploaded: list[tuple[int, str]] = []

    async def upload_avatar(_self: object, data: bytes, content_type: str) -> str:
        uploaded.append((len(data), content_type))
        return "https://cdn.example/avatars/x.png"

    monkeypatch.setattr(oauth_avatar.MediaService, "upload_avatar", upload_avatar)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "avatars.yandex.net":
            return httpx.Response(302, headers={"location": "https://sun9-1.userapi.com/a.png"})
        return httpx.Response(200, content=PNG, headers={"content-type": "image/png"})

    serve(monkeypatch, handler)

    adopted = await oauth_avatar.adopt_avatar(session, member.id, "https://avatars.yandex.net/x")
    again = await oauth_avatar.adopt_avatar(session, member.id, "https://avatars.yandex.net/y")

    await session.refresh(member)
    assert (adopted, again) == (True, False)
    assert member.avatar_url == "https://cdn.example/avatars/x.png"
    assert uploaded == [(len(PNG), "image/png")]


async def test_a_redirect_off_the_provider_is_not_followed(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    member: User,
) -> None:
    """Редирект проверяется так же, как первый адрес."""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.host)
        return httpx.Response(302, headers={"location": "http://10.0.0.1/internal"})

    serve(monkeypatch, handler)

    assert (
        await oauth_avatar.adopt_avatar(session, member.id, "https://avatars.yandex.net/x") is False
    )
    assert seen == ["avatars.yandex.net"]


async def test_sign_in_queues_the_photo_without_waiting_for_it(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    member: User,
) -> None:
    """Вход ставит задачу и не ждёт проверки картинки."""
    monkeypatch.setattr(settings, "oauth_vk_client_id", "54321")
    queued: list[tuple[str, str]] = []

    async def kiq(user_id: str, url: str) -> None:
        queued.append((user_id, url))

    monkeypatch.setattr(jobs.adopt_avatar_task, "kiq", kiq)

    async def exchange(_provider: object, _grant: Grant) -> ExternalProfile:
        return ExternalProfile(
            provider="vk",
            subject="vk-1",
            email=member.email,
            display_name="Иван",
            email_verified=True,
            avatar_url="https://sun9-1.userapi.com/a",
        )

    monkeypatch.setattr(oauth, "exchange", exchange)
    started = await client.post(f"{AUTH}/oauth/vk/start")
    state = httpx.URL(started.json()["url"]).params["state"]

    answered = await client.post(
        f"{AUTH}/oauth/vk/code",
        json={"code": "c", "state": state, "device_id": "d"},
    )

    assert answered.json()["status"] == "signed_in"
    assert queued == [(str(member.id), "https://sun9-1.userapi.com/a")]


async def test_a_service_reader_deletes_the_account_with_the_email_alone(
    client: AsyncClient,
    session: AsyncSession,
    member: User,
) -> None:
    """Входящему через Яндекс или VK ID код из письма не нужен — нужна почта."""
    await OAuthService(session).link(
        member,
        ExternalProfile(provider="yandex", subject="ya-1", email=member.email, display_name=None),
    )

    profile = await client.get(f"{API}/me", headers=as_user(member))
    assert profile.json()["service_login"] is True

    refused = await client.request(
        "DELETE",
        f"{API}/me",
        headers=as_user(member),
        json={"confirmation": "not-my@address.org"},
    )
    assert refused.json()["error"]["code"] == "confirmation_mismatch"

    deleted = await client.request(
        "DELETE",
        f"{API}/me",
        headers=as_user(member),
        json={"confirmation": member.email.upper()},
    )

    assert deleted.status_code == 204
    assert await session.scalar(select(func.count()).select_from(User)) == 0


async def test_a_reader_without_a_service_still_confirms_with_a_code(
    client: AsyncClient,
    member: User,
) -> None:
    """Аккаунту по почте одного адреса мало: украденная вкладка его знает."""
    profile = await client.get(f"{API}/me", headers=as_user(member))
    assert profile.json()["service_login"] is False

    refused = await client.request(
        "DELETE",
        f"{API}/me",
        headers=as_user(member),
        json={"confirmation": member.email},
    )

    assert refused.json()["error"]["code"] == "code_required"
