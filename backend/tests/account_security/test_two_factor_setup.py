"""Второй фактор: настройка."""

import pyotp
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AuthenticationError
from app.core.secrets import unseal
from app.features.auth.models import TwoFactor
from app.features.auth.two_factor import STEP_SECONDS, TwoFactorService, qr_svg
from app.models import User
from tests.account_security.conftest import enable_totp


async def test_secret_is_stored_encrypted(session: AsyncSession, member: User) -> None:
    """В базе лежит шифртекст, а не секрет.

    По секрету TOTP **вычисляется** код — хешировать его нельзя, он читается
    на каждой проверке. Значит утечка одной только базы отдавала бы вместе с
    ней все вторые факторы сразу.
    """
    secret = await enable_totp(session, member)
    record = await session.get(TwoFactor, member.id)

    assert record is not None
    assert record.secret != secret
    assert unseal(record.secret) == secret


async def test_setup_hands_out_backup_codes(session: AsyncSession, member: User) -> None:
    """Второй фактор включается только вместе с резервными кодами.

    TOTP без них — это способ потерять аккаунт вместе с телефоном, а не
    способ его защитить.
    """
    guard = TwoFactorService(session)
    secret, uri = await guard.begin_setup(member)

    codes = await guard.enable(member, pyotp.TOTP(secret, interval=STEP_SECONDS).now())

    assert len(codes) == len(set(codes)) == 10
    assert await guard.unused_codes(member.id) == 10
    assert uri.startswith("otpauth://totp/")
    assert qr_svg(uri).startswith("<svg")


async def test_setup_is_not_active_until_the_first_code(
    session: AsyncSession,
    member: User,
) -> None:
    """Выданный секрет ещё не запирает вход.

    Иначе опечатка при настройке — приложение приняло не тот секрет —
    оставляла бы читателя снаружи собственного аккаунта.
    """
    guard = TwoFactorService(session)
    await guard.begin_setup(member)

    assert await guard.is_required(member) is False


async def test_wrong_code_does_not_enable(session: AsyncSession, member: User) -> None:
    """Неверный код не включает второй фактор."""
    guard = TwoFactorService(session)
    await guard.begin_setup(member)

    with pytest.raises(AuthenticationError):
        await guard.enable(member, "000000")

    assert await guard.is_required(member) is False
