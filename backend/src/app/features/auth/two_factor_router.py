"""HTTP-эндпоинты настройки второго фактора.

Второй шаг самого входа (`POST /auth/2fa`) живёт в ядре входа: он выдаёт
пару токенов, как и остальные способы войти. Здесь — включение, выключение и
резервные коды.
"""

from fastapi import APIRouter, status

from app.core.deps import CurrentUserDep, SessionDep
from app.core.ratelimit import AuthRateLimit
from app.features.auth.dependencies import GuardDep
from app.features.auth.schemas import (
    BackupCodes,
    ReauthRequest,
    TwoFactorCode,
    TwoFactorSetup,
    TwoFactorState,
)
from app.features.auth.service.notices import notify_security
from app.features.auth.two_factor import qr_svg
from app.features.users.reauth import require_reauth

router = APIRouter()


@router.get("/2fa", summary="Состояние второго фактора")
async def two_factor_state(user: CurrentUserDep, guard: GuardDep) -> TwoFactorState:
    """Включён ли второй фактор и сколько осталось резервных кодов."""
    record = await guard.state(user.id)
    return TwoFactorState(
        enabled=record is not None and record.is_active(),
        backup_codes_left=await guard.unused_codes(user.id),
    )


@router.post(
    "/2fa/setup",
    summary="Начать настройку второго фактора",
    dependencies=[AuthRateLimit],
)
async def start_two_factor(
    payload: ReauthRequest,
    session: SessionDep,
    user: CurrentUserDep,
    guard: GuardDep,
) -> TwoFactorSetup:
    """Выдаёт секрет, адрес `otpauth://` и QR для приложения.

    Подтверждение личности здесь такое же, как у смены почты и удаления
    аккаунта: включение второго фактора меняет способ входа, и открытой
    вкладки для этого недостаточно.
    """
    await require_reauth(session, user, payload.password, code=payload.code)
    secret, uri = await guard.begin_setup(user)
    return TwoFactorSetup(secret=secret, otpauth_uri=uri, qr_svg=qr_svg(uri))


@router.post(
    "/2fa/enable",
    summary="Включить второй фактор",
    dependencies=[AuthRateLimit],
)
async def enable_two_factor(
    payload: TwoFactorCode,
    session: SessionDep,
    user: CurrentUserDep,
    guard: GuardDep,
) -> BackupCodes:
    """Проверяет первый код и включает второй фактор.

    Резервные коды возвращаются здесь же и только здесь: хранится их
    отпечаток, повторить выдачу нельзя даже нам. Второй фактор без них — это
    способ потерять аккаунт вместе с телефоном, а не способ его защитить.
    """
    codes = await guard.enable(user, payload.code)
    await notify_security(session, user, "Включён второй фактор входа")
    return BackupCodes(codes=codes)


@router.post(
    "/2fa/disable",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Выключить второй фактор",
    dependencies=[AuthRateLimit],
)
async def disable_two_factor(
    payload: TwoFactorCode,
    session: SessionDep,
    user: CurrentUserDep,
    guard: GuardDep,
) -> None:
    """Снимает второй фактор. Код спрашивается: это снятие защиты."""
    await guard.disable(user, payload.code)
    await notify_security(session, user, "Второй фактор входа выключен")


@router.post(
    "/2fa/backup-codes",
    summary="Выпустить резервные коды заново",
    dependencies=[AuthRateLimit],
)
async def reissue_backup_codes(
    payload: ReauthRequest,
    session: SessionDep,
    user: CurrentUserDep,
    guard: GuardDep,
) -> BackupCodes:
    """Выдаёт новый набор кодов, гася прежние."""
    await require_reauth(session, user, payload.password, code=payload.code)
    codes = await guard.reissue_backup_codes(user)
    await notify_security(session, user, "Выпущены новые резервные коды")
    return BackupCodes(codes=codes)
