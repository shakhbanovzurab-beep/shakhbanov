"""Второй фактор: вход, одноразовые и резервные коды."""

from datetime import UTC, datetime, timedelta

import pyotp
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AuthenticationError, ConflictError, TwoFactorRequiredError
from app.features.auth.models import BackupCode, TwoFactor
from app.features.auth.service import AuthService
from app.features.auth.two_factor import (
    STEP_SECONDS,
    TwoFactorService,
    matching_slot,
    require_second_factor,
)
from app.models import User
from tests.account_security.conftest import PASSWORD, context, enable_totp


async def test_password_login_stops_at_the_second_factor(
    session: AsyncSession,
    member: User,
) -> None:
    """Верный пароль сам по себе больше не открывает аккаунт."""
    await enable_totp(session, member)

    with pytest.raises(TwoFactorRequiredError):
        await AuthService(session).login(member.email, PASSWORD, context())


async def test_every_way_in_respects_the_second_factor(
    session: AsyncSession,
    member: User,
) -> None:
    """Вход по коду из письма второй фактор не обходит.

    Иначе он снимается нажатием «войти по коду», а почта у угонщика, как
    правило, уже есть — и защита существует только на бумаге.
    """
    await enable_totp(session, member)

    with pytest.raises(TwoFactorRequiredError):
        await require_second_factor(session, member)


async def test_a_code_works_once(session: AsyncSession, member: User) -> None:
    """Подсмотренный код не действует все свои полминуты.

    Без отметки принятого окна перехват шести цифр — по плечу, в фишинговой
    форме — перестал бы быть разовым.
    """
    secret = await enable_totp(session, member)
    guard = TwoFactorService(session)
    # Следующее окно: код текущего погашен самим включением — это то же
    # правило, и оно тоже проверяется здесь.
    later = int(datetime.now(UTC).timestamp()) + STEP_SECONDS
    code = pyotp.TOTP(secret, interval=STEP_SECONDS).at(later)

    await guard.consume(member, code)

    with pytest.raises(AuthenticationError, match="уже использован"):
        await guard.consume(member, code)


async def test_clock_drift_of_one_window_is_tolerated(session: AsyncSession) -> None:
    """Часы телефона убегают; полминуты расхождения — это норма."""
    secret = pyotp.random_base32()
    now = datetime.now(UTC)
    earlier = pyotp.TOTP(secret, interval=STEP_SECONDS).at(
        int((now - timedelta(seconds=STEP_SECONDS)).timestamp()),
    )
    far = pyotp.TOTP(secret, interval=STEP_SECONDS).at(
        int((now - timedelta(seconds=STEP_SECONDS * 5)).timestamp()),
    )

    assert matching_slot(secret, earlier, now) is not None
    assert matching_slot(secret, far, now) is None


async def test_backup_code_works_once(session: AsyncSession, member: User) -> None:
    """Резервный код одноразовый — в этом весь его смысл."""
    await enable_totp(session, member)
    guard = TwoFactorService(session)
    codes = await guard.reissue_backup_codes(member)

    await guard.consume(member, codes[0])

    assert await guard.unused_codes(member.id) == 9
    with pytest.raises(AuthenticationError):
        await guard.consume(member, codes[0])


async def test_backup_codes_are_not_stored_in_the_clear(
    session: AsyncSession,
    member: User,
) -> None:
    """В базе лежит отпечаток, а не код."""
    await enable_totp(session, member)
    codes = await TwoFactorService(session).reissue_backup_codes(member)
    stored = (
        await session.scalars(select(BackupCode).where(BackupCode.user_id == member.id))
    ).all()

    assert all(row.code_hash not in codes for row in stored)


async def test_reissue_burns_the_previous_codes(session: AsyncSession, member: User) -> None:
    """Новый набор гасит прежний: иначе украденный лист остаётся рабочим."""
    await enable_totp(session, member)
    guard = TwoFactorService(session)
    first = await guard.reissue_backup_codes(member)

    await guard.reissue_backup_codes(member)

    with pytest.raises(AuthenticationError):
        await guard.consume(member, first[0])


async def test_disable_requires_a_code(session: AsyncSession, member: User) -> None:
    """Снятие защиты стоит столько же, сколько вход под ней."""
    secret = await enable_totp(session, member)
    guard = TwoFactorService(session)

    with pytest.raises(AuthenticationError):
        await guard.disable(member, "000000")
    assert await guard.is_required(member) is True

    # Следующее окно: код текущего уже погашен включением.
    later = int(datetime.now(UTC).timestamp()) + STEP_SECONDS
    await guard.disable(member, pyotp.TOTP(secret, interval=STEP_SECONDS).at(later))

    assert await guard.is_required(member) is False
    assert await guard.unused_codes(member.id) == 0


async def test_unreadable_secret_is_a_clear_refusal(
    session: AsyncSession,
    member: User,
) -> None:
    """Смена SECRET_KEY не должна ронять вход пятисоткой.

    Читатель обязан получить внятный отказ и возможность настроить фактор
    заново, а не «внутреннюю ошибку сервера» на форме входа.
    """
    await enable_totp(session, member)
    record = await session.get(TwoFactor, member.id)
    assert record is not None
    record.secret = "это не наш шифртекст"
    await session.commit()

    with pytest.raises(ConflictError, match="повреждены"):
        await TwoFactorService(session).consume(member, "000000")
