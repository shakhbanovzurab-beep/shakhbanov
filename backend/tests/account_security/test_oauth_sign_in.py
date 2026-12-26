"""Вход через сторонние сервисы: чей аккаунт открывает чужой профиль."""

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import ConflictError
from app.features.auth import oauth_providers
from app.features.auth.models import OAuthAccount
from app.features.auth.oauth import ExternalProfile
from app.features.auth.oauth_service import LinkRequired, OAuthService, SignupRequired
from app.features.auth.oauth_signup import OAuthSignup
from app.models import User
from tests.account_security.conftest import context


def test_provider_without_credentials_is_invisible() -> None:
    """Кнопка входа, ведущая в отказ, хуже отсутствующей."""
    assert oauth_providers.enabled() == []
    with pytest.raises(Exception, match="не подключён"):
        oauth_providers.require("google")


def test_authorize_url_carries_state_and_return_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Адрес возврата, метка `state` и отпечаток PKCE уходят провайдеру."""
    monkeypatch.setattr(settings, "oauth_google_client_id", "client-123")
    monkeypatch.setattr(settings, "oauth_google_client_secret", settings.secret_key)

    provider = oauth_providers.require("google")
    url = httpx.URL(oauth_providers.authorize_url(provider, "s-t-a-t-e", "challenge"))

    assert url.params["state"] == "s-t-a-t-e"
    assert url.params["client_id"] == "client-123"
    assert url.params["code_challenge"] == "challenge"
    assert url.params["code_challenge_method"] == "S256"
    assert url.params["redirect_uri"].endswith("/api/v1/auth/oauth/google/callback")
    assert [item.key for item in oauth_providers.enabled()] == ["google"]


async def test_sign_in_finds_the_account_by_subject(
    session: AsyncSession,
    member: User,
) -> None:
    """Привязка ищется по неизменному идентификатору, а не по почте.

    Почту у провайдера меняют, и вход по ней означал бы, что чужой аккаунт
    достаётся занявшему освободившийся адрес.
    """
    service = OAuthService(session)
    profile = ExternalProfile(
        provider="google",
        subject="sub-1",
        email=member.email,
        display_name="Участник",
    )
    await service.link(member, profile)

    moved = ExternalProfile(
        provider="google",
        subject="sub-1",
        email="new-address@example.org",
        display_name="Участник",
    )
    found = await service.sign_in(moved)

    assert found.id == member.id


async def test_an_unconfirmed_email_does_not_hand_over_the_account(
    session: AsyncSession,
    member: User,
) -> None:
    """Почта, которой провайдер не подтверждал, не открывает чужой аккаунт.

    Иначе достаточно вписать чужой адрес в профиль у провайдера. Совпадение
    лишь предлагает привязку по коду из письма — и ничего не привязывает.
    """
    service = OAuthService(session)
    profile = ExternalProfile(
        provider="github",
        subject="stranger",
        email=member.email,
        display_name="Кто-то",
    )

    with pytest.raises(LinkRequired) as offered:
        await service.sign_in(profile)

    assert offered.value.user.id == member.id
    assert await service.linked(member.id) == []


async def test_a_confirmed_email_links_the_account_at_once(
    session: AsyncSession,
    member: User,
) -> None:
    """Почту подтвердил провайдер — быстрый вход не ждёт кода из письма."""
    service = OAuthService(session)
    profile = ExternalProfile(
        provider="yandex",
        subject="ya-1",
        email=member.email.upper(),
        display_name="Участник",
        email_verified=True,
    )

    found = await service.sign_in(profile)

    assert found.id == member.id
    assert [row.provider for row in await service.linked(member.id)] == ["yandex"]
    # Пароль подтверждённого аккаунта остаётся: его задал владелец ящика.
    assert found.password_hash is not None


async def test_a_new_reader_is_asked_for_consent_before_an_account(
    session: AsyncSession,
) -> None:
    """Аккаунт не заводится до галочки «согласен на обработку данных»."""
    profile = ExternalProfile(
        provider="vk",
        subject="vk-new",
        email="new@example.org",
        display_name="Новый",
        email_verified=True,
    )

    with pytest.raises(SignupRequired):
        await OAuthService(session).sign_in(profile)

    assert await session.scalar(select(User).where(User.email == "new@example.org")) is None


async def test_one_profile_belongs_to_one_account(
    session: AsyncSession,
    member: User,
    author: User,
) -> None:
    """Один профиль провайдера не может открывать два аккаунта."""
    service = OAuthService(session)
    profile = ExternalProfile(
        provider="google",
        subject="shared",
        email="shared@example.org",
        display_name="Общий",
    )
    await service.link(member, profile)

    with pytest.raises(ConflictError, match="другому аккаунту"):
        await service.link(author, profile)


async def test_linking_twice_is_idempotent(session: AsyncSession, member: User) -> None:
    """Повторное подключение того же профиля не заводит вторую привязку."""
    service = OAuthService(session)
    profile = ExternalProfile(
        provider="google",
        subject="same",
        email="same@example.org",
        display_name="Тот же",
    )

    first = await service.link(member, profile)
    second = await service.link(member, profile)

    assert first.id == second.id
    assert len(await service.linked(member.id)) == 1


async def test_the_last_way_in_cannot_be_unlinked(session: AsyncSession) -> None:
    """Отключив единственную привязку, читатель заперся бы снаружи."""
    service = OAuthService(session)
    profile = ExternalProfile(
        provider="google",
        subject="only",
        email=None,
        display_name="Без почты",
    )
    user = await OAuthSignup(session).register(profile, context(), marketing_consent=False)

    with pytest.raises(ConflictError, match="единственный способ"):
        await service.unlink(user, "google")

    assert len(await service.linked(user.id)) == 1


async def test_unlink_works_when_a_password_remains(
    session: AsyncSession,
    member: User,
) -> None:
    """С паролем в аккаунте привязку отключить можно."""
    service = OAuthService(session)
    await service.link(
        member,
        ExternalProfile(provider="google", subject="extra", email=None, display_name=None),
    )

    await service.unlink(member, "google")

    assert await service.linked(member.id) == []


async def test_registration_records_consents_and_trusts_the_email(
    session: AsyncSession,
) -> None:
    """Почту подтвердил провайдер; согласия записаны так же, как у формы почты."""
    profile = ExternalProfile(
        provider="vk",
        subject="fresh",
        email="Fresh@Example.org",
        display_name="Новый читатель",
        email_verified=True,
    )

    user = await OAuthSignup(session).register(profile, context(), marketing_consent=True)

    assert user.email == "fresh@example.org"
    assert user.email_verified_at is not None
    assert user.terms_accepted_at is not None
    assert user.marketing_consent_at is not None
    linked = (
        await session.scalars(select(OAuthAccount).where(OAuthAccount.user_id == user.id))
    ).all()
    assert [row.provider for row in linked] == ["vk"]


async def test_registration_without_newsletter_consent_sends_no_newsletter(
    session: AsyncSession,
) -> None:
    """Вторая галочка необязательна, и без неё рассылки нет."""
    profile = ExternalProfile(
        provider="yandex",
        subject="quiet",
        email="quiet@example.org",
        display_name="Тихий",
        email_verified=True,
    )

    user = await OAuthSignup(session).register(profile, context(), marketing_consent=False)

    assert user.marketing_consent_at is None
    assert user.terms_accepted_at is not None
