"""Кабинет: живые сессии читателя."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.features.auth.models import RefreshToken
from app.features.auth.service import AuthService
from app.features.auth.sessions import SessionService, describe_agent, mask_ip
from app.models import User
from app.shared.context import RequestContext
from app.shared.enums import DeviceType, Locale


def sessions_of(session: AsyncSession) -> SessionService:
    """Сервис живых сессий поверх сессии теста."""
    return SessionService(session, AuthService(session))


def make_context() -> RequestContext:
    """Пустой контекст запроса для вызовов сервиса напрямую."""
    return RequestContext(
        locale=Locale.RU,
        device_type=DeviceType.DESKTOP,
        os_family=None,
        browser_family=None,
        country=None,
        region=None,
        referrer_host=None,
        utm_source=None,
        anonymous_id=None,
        session_id="",
        ip_address=None,
        user_agent=None,
    )


def test_session_hides_the_exact_address() -> None:
    """Читателю нужно узнать своё устройство, а не получить точку на карте."""
    assert mask_ip("203.0.113.42") == "203.0.113.x"
    assert mask_ip("2001:db8::1").endswith("…")
    assert mask_ip("не адрес") is None
    assert mask_ip(None) is None


def test_session_describes_the_agent() -> None:
    """Строка User-Agent превращается в браузер и систему."""
    browser, system = describe_agent(
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    )

    assert "Chrome" in browser
    assert "Mac" in system


async def test_sessions_list_marks_the_current_one(
    session: AsyncSession,
    reader: User,
) -> None:
    """Текущее устройство должно быть отмечено — иначе его закроют первым."""
    now = datetime.now(UTC)
    session.add(
        RefreshToken(
            user_id=reader.id,
            jti="jti-current",
            expires_at=now + timedelta(days=30),
            user_agent="Mozilla/5.0 (X11; Linux x86_64) Firefox/141.0",
            ip_address="203.0.113.7",
        ),
    )
    session.add(
        RefreshToken(
            user_id=reader.id,
            jti="jti-other",
            expires_at=now + timedelta(days=30),
        ),
    )
    await session.commit()

    rows = await sessions_of(session).list_for_user(reader.id, "jti-current")

    assert {row.is_current for row in rows} == {True, False}
    current = next(row for row in rows if row.is_current)
    assert current.ip_hint == "203.0.113.x"


async def test_expired_sessions_are_not_listed(session: AsyncSession, reader: User) -> None:
    """Вкладка отвечает на вопрос «откуда войдут сейчас», а не «кто входил»."""
    now = datetime.now(UTC)
    session.add(
        RefreshToken(
            user_id=reader.id,
            jti="jti-expired",
            expires_at=now - timedelta(days=1),
        ),
    )
    session.add(
        RefreshToken(
            user_id=reader.id,
            jti="jti-revoked",
            expires_at=now + timedelta(days=30),
            revoked_at=now,
        ),
    )
    await session.commit()

    assert await sessions_of(session).list_for_user(reader.id, None) == []


async def test_sessions_of_another_reader_are_not_revocable(
    session: AsyncSession,
    reader: User,
    stranger: User,
) -> None:
    """Чужую сессию нельзя завершить, подставив её идентификатор."""
    theirs = RefreshToken(
        user_id=stranger.id,
        jti="jti-theirs",
        expires_at=datetime.now(UTC) + timedelta(days=30),
    )
    session.add(theirs)
    await session.commit()

    with pytest.raises(NotFoundError):
        await sessions_of(session).revoke_one(
            reader,
            theirs.id,
            "jti-mine",
            make_context(),
        )

    await session.refresh(theirs)
    assert theirs.revoked_at is None
