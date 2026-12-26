"""Второй фактор входа: TOTP и резервные коды.

Второй фактор вводится вместе с резервными кодами и никак иначе. TOTP без
резервных кодов — это не защита аккаунта, а способ его потерять: телефон
теряют, ломают и меняют чаще, чем угоняют пароли, и восстановление в этом
случае превращается в переписку с владельцем сайта. Поэтому `enable` выдаёт
коды в том же ответе, которым включает фактор, и включить фактор без них
нельзя по построению.

Второй фактор действует на **все** способы входа — пароль, код из письма,
ссылку из письма. Иначе он обходится нажатием «войти по ссылке», и весь смысл
пропадает: почта у угонщика, как правило, уже есть.

Секрет хранится зашифрованным, код проверяется с допуском в одно окно (часы на
телефоне убегают), а принятое окно запоминается — подсмотренный код не
работает второй раз.
"""

import binascii
import hmac
import secrets
from base64 import b32decode
from datetime import UTC, datetime
from hashlib import sha256
from typing import Final
from uuid import UUID

import pyotp
import segno
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    TwoFactorRequiredError,
)
from app.core.logging import get_logger
from app.core.secrets import seal, unseal
from app.features.auth.models import BackupCode, TwoFactor
from app.features.users.models import User

log = get_logger(__name__)

# Длина шага TOTP в секундах — значение по умолчанию RFC 6238, его ждут все
# приложения-аутентификаторы.
STEP_SECONDS: Final = 30
# Сколько соседних окон принимается. Единица — это ±30 секунд: покрывает
# расхождение часов телефона и время на ввод, но не превращает код в
# полутораминутный.
DRIFT_WINDOWS: Final = 1

# Сколько резервных кодов выдаётся за раз и как они выглядят.
BACKUP_CODES: Final = 10
BACKUP_GROUPS: Final = 2
BACKUP_GROUP_LENGTH: Final = 5
# Алфавит без похожих знаков: код переписывают с экрана руками, и «0» против
# «O» здесь стоит неудавшегося входа.
BACKUP_ALPHABET: Final = "abcdefghjkmnpqrstuvwxyz23456789"

# Ширина QR в пикселях на стороне клиента задаётся вёрсткой; здесь только
# масштаб модуля, от которого зависит размер разметки.
_QR_SCALE: Final = 4


def _digest(code: str) -> str:
    """Отпечаток резервного кода.

    HMAC на секрете приложения, а не argon2: код высокоэнтропийный и
    одноразовый — перебирать его по утёкшему отпечатку бессмысленно, — зато
    проверка становится поиском по индексу вместо десяти дорогих сверок
    подряд. Ключ приложения в HMAC означает, что одной базы для подбора мало.
    """
    key = settings.secret_key.get_secret_value().encode()
    return hmac.new(key, code.strip().lower().encode(), sha256).hexdigest()


def new_backup_code() -> str:
    """Резервный код вида `abcde-23456`."""
    groups = [
        "".join(secrets.choice(BACKUP_ALPHABET) for _ in range(BACKUP_GROUP_LENGTH))
        for _ in range(BACKUP_GROUPS)
    ]
    return "-".join(groups)


def provisioning_uri(secret: str, email: str) -> str:
    """Адрес `otpauth://`, который читает приложение-аутентификатор."""
    return pyotp.TOTP(secret, interval=STEP_SECONDS).provisioning_uri(
        name=email,
        issuer_name=settings.project_name,
    )


def qr_svg(uri: str) -> str:
    """QR с настройкой второго фактора — разметкой, а не картинкой.

    SVG рисуется на сервере и приезжает строкой. Библиотека QR в браузере
    стоила бы полутора сотен килобайт скрипта ради одного экрана, который
    открывают однажды, а внешний генератор означал бы, что секрет второго
    фактора уходит на чужой сервер.
    """
    return segno.make(uri, error="m").svg_inline(scale=_QR_SCALE, omitsize=True)


def matching_slot(secret: str, code: str, now: datetime | None = None) -> int | None:
    """Номер окна, в котором код верен; `None` — код не подходит.

    Своя проверка вместо `TOTP.verify` нужна ради номера окна: без него нечего
    записать в `last_slot`, и подсмотренный код продолжает работать все свои
    полминуты.
    """
    digits = code.strip().replace(" ", "")
    if not digits.isdigit():
        return None
    try:
        totp = pyotp.TOTP(secret, interval=STEP_SECONDS)
        moment = int((now or datetime.now(UTC)).timestamp())
        current = moment // STEP_SECONDS
        for offset in range(-DRIFT_WINDOWS, DRIFT_WINDOWS + 1):
            slot = current + offset
            if hmac.compare_digest(totp.at(slot * STEP_SECONDS), digits):
                return slot
    except binascii.Error:
        # Секрет расшифровался, но не является base32. Так выглядит запись,
        # пережившая смену формата хранения: это не «код неверен», но и
        # падать пятисоткой на форме входа нельзя — вызывающий отличит эти
        # случаи по `_secret_of`, который проверяет секрет заранее.
        return None
    return None


def _is_base32(secret: str) -> bool:
    """Годится ли строка как секрет TOTP."""
    try:
        b32decode(secret, casefold=True)
    except binascii.Error:
        return False
    return True


class TwoFactorService:
    """Настройка второго фактора и проверка его при входе."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def state(self, user_id: UUID) -> TwoFactor | None:
        """Запись второго фактора читателя, подтверждённая или нет."""
        return await self._session.get(TwoFactor, user_id)

    async def is_required(self, user: User) -> bool:
        """Нужен ли второй фактор при входе этого читателя."""
        record = await self.state(user.id)
        return record is not None and record.is_active()

    async def unused_codes(self, user_id: UUID) -> int:
        """Сколько резервных кодов осталось."""
        return (
            await self._session.scalar(
                select(func.count())
                .select_from(BackupCode)
                .where(BackupCode.user_id == user_id, BackupCode.used_at.is_(None)),
            )
        ) or 0

    async def begin_setup(self, user: User) -> tuple[str, str]:
        """Заводит неподтверждённый секрет и возвращает его вместе с адресом.

        Повторный вызов выдаёт новый секрет: читатель, начавший настройку и
        удаливший приложение на полпути, должен иметь возможность начать
        заново. Уже подтверждённый фактор так не перезаписывается — для смены
        его сначала выключают.
        """
        existing = await self.state(user.id)
        if existing is not None and existing.is_active():
            raise ConflictError("Второй фактор уже включён", code="mfa_already_on")

        secret = pyotp.random_base32()
        if existing is None:
            self._session.add(TwoFactor(user_id=user.id, secret=seal(secret)))
        else:
            existing.secret = seal(secret)
            existing.last_slot = None
        await self._session.commit()
        return secret, provisioning_uri(secret, user.email)

    async def enable(self, user: User, code: str) -> list[str]:
        """Включает второй фактор и выдаёт резервные коды.

        Коды показываются один раз и возвращаются только отсюда: хранится их
        отпечаток, и повторить выдачу нельзя даже нам.
        """
        record = await self._require_setup(user)
        secret = self._secret_of(record)
        slot = matching_slot(secret, code)
        if slot is None:
            raise AuthenticationError("Код неверен", code="mfa_code_invalid")

        record.confirmed_at = datetime.now(UTC)
        record.last_slot = slot
        await self._session.commit()
        log.info("mfa_enabled", user_id=str(user.id))
        return await self.reissue_backup_codes(user)

    async def disable(self, user: User, code: str) -> None:
        """Выключает второй фактор и убирает резервные коды.

        Код спрашивается и здесь: выключение — это снятие защиты, и оно должно
        стоить ровно столько же, сколько вход под ней. Иначе украденная
        вкладка снимает второй фактор одним нажатием.
        """
        record = await self.state(user.id)
        if record is None or not record.is_active():
            raise NotFoundError("Второй фактор не включён", code="mfa_absent")
        await self.consume(user, code)
        await self._session.delete(record)
        await self._drop_backup_codes(user.id)
        await self._session.commit()
        log.info("mfa_disabled", user_id=str(user.id))

    async def reissue_backup_codes(self, user: User) -> list[str]:
        """Выдаёт новый набор резервных кодов, гася прежние."""
        await self._drop_backup_codes(user.id)
        codes = [new_backup_code() for _ in range(BACKUP_CODES)]
        self._session.add_all(
            BackupCode(user_id=user.id, code_hash=_digest(code)) for code in codes
        )
        await self._session.commit()
        return codes

    async def consume(self, user: User, code: str) -> None:
        """Проверяет код второго фактора: из приложения или резервный.

        Резервный код гасится при использовании — в этом его смысл. Код из
        приложения гасится по-другому: запоминается его окно, и следующий код
        обязан быть из более позднего.
        """
        record = await self.state(user.id)
        if record is None or not record.is_active():
            raise NotFoundError("Второй фактор не включён", code="mfa_absent")

        slot = matching_slot(self._secret_of(record), code)
        if slot is not None:
            if record.last_slot is not None and slot <= record.last_slot:
                raise AuthenticationError(
                    "Этот код уже использован — дождитесь следующего",
                    code="mfa_code_used",
                )
            record.last_slot = slot
            await self._session.commit()
            return

        if await self._consume_backup(user.id, code):
            return
        raise AuthenticationError("Код неверен", code="mfa_code_invalid")

    async def _consume_backup(self, user_id: UUID, code: str) -> bool:
        """Гасит резервный код, если он найден и ещё не использован."""
        now = datetime.now(UTC)
        used = await self._session.scalars(
            update(BackupCode)
            .where(
                BackupCode.user_id == user_id,
                BackupCode.code_hash == _digest(code),
                BackupCode.used_at.is_(None),
            )
            .values(used_at=now)
            .returning(BackupCode.id),
        )
        matched = used.first() is not None
        await self._session.commit()
        if matched:
            log.info("mfa_backup_code_used", user_id=str(user_id))
        return matched

    async def _drop_backup_codes(self, user_id: UUID) -> None:
        """Убирает все резервные коды читателя."""
        await self._session.execute(delete(BackupCode).where(BackupCode.user_id == user_id))

    async def _require_setup(self, user: User) -> TwoFactor:
        """Начатая, но не подтверждённая настройка."""
        record = await self.state(user.id)
        if record is None:
            raise NotFoundError("Настройка не начата", code="mfa_setup_absent")
        if record.is_active():
            raise ConflictError("Второй фактор уже включён", code="mfa_already_on")
        return record

    @staticmethod
    def _secret_of(record: TwoFactor) -> str:
        """Расшифрованный секрет.

        Нечитаемый секрет означает смену `SECRET_KEY` приложения. Падать
        пятисоткой здесь нельзя: читатель обязан получить внятный отказ и
        настроить фактор заново.
        """
        secret = unseal(record.secret)
        if secret is not None and not _is_base32(secret):
            # Расшифровалось, но секретом TOTP не является: так выглядит
            # запись, пережившая смену формата хранения.
            secret = None
        if secret is None:
            raise ConflictError(
                "Настройки второго фактора повреждены — включите его заново",
                code="mfa_secret_unreadable",
            )
        return secret


async def require_second_factor(session: AsyncSession, user: User) -> None:
    """Останавливает вход, если у аккаунта включён второй фактор.

    Функция модуля, а не метод сервиса входа: правило одно на все способы
    войти — пароль, код из письма, ссылку из письма, сторонний сервис, — и его
    копия в каждом означала бы, что однажды одна из копий отстанет и второй
    фактор перестанет действовать на один из путей.

    Отказ, а не отдельный тип ответа: у эндпоинта входа уже есть такая
    развилка — неподтверждённая почта останавливает его тем же способом, — и
    второй формат ответа на том же маршруте пришлось бы разбирать каждому
    клиенту. Маршрутизатор превращает отказ в короткоживущий challenge-токен
    в cookie и код `mfa_required`.
    """
    if await TwoFactorService(session).is_required(user):
        raise TwoFactorRequiredError(user.id)
