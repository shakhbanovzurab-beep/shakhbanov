"""Отправщик дайджеста: захват, проверка, письмо, итог в журнал.

Обещание здесь одно — **не больше одного письма на выпуск**. Отсюда три
решения.

Захват отдельной короткой транзакцией: `FOR UPDATE SKIP LOCKED` переводит
пачку в `sending` с арендой и сразу фиксируется. Второй воркер возьмёт
другие строки, а SMTP идёт вне транзакции — держать блокировку, пока
почтовый сервер думает, значит ставить в очередь всех остальных.

Строка, застрявшая в `sending` дольше аренды, закрывается отказом, а не
отправляется заново: воркер мог упасть после того, как сервер принял письмо,
но до записи итога. Потерянное письмо видно в журнале; второе письмо тому же
человеку — только в его ящике.

Повторяется только то, что заведомо не ушло: отказ соединиться и явный
временный отказ сервера (4xx). Обрыв или тайм-аут после передачи письма —
исход неизвестен, и такой выпуск закрывается отказом с пометкой.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

import aiosmtplib
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import affected_rows
from app.core.logging import get_logger
from app.core.mail import send_now
from app.features.users.emails import digest_letter
from app.features.users.mailing.consent import may_send
from app.features.users.mailing.content import collect_entries, unsubscribe_url
from app.features.users.mailing.models import DigestDelivery, DigestStatus
from app.features.users.models import User, UserSettings

log = get_logger(__name__)

# Сколько выпусков берёт один проход. Почтовый провайдер считает письма в час,
# и выпустить всю базу разом — верный способ попасть в серый список.
BATCH: Final = 50
# Срок аренды: дольше пачки, даже если каждое письмо упрётся в тайм-аут SMTP.
LEASE: Final = timedelta(minutes=30)
MAX_ATTEMPTS: Final = 4
# Пауза перед повтором: 5, 20, 80 минут — почтовый сервер, отказавший
# временно, обычно оживает за минуты, а не за секунды.
BACKOFF_BASE: Final = timedelta(minutes=5)
# Выпуск старше этого не отправляется: утреннее письмо, пришедшее к ночи,
# хуже пропущенного.
MAX_AGE: Final = timedelta(hours=12)
# За какой срок собирается подборка, если читатель получает письмо впервые.
LOOKBACK: Final = timedelta(days=7)
# Коды SMTP от 500 — окончательный отказ, ниже — временный (RFC 5321, 4.2.1).
_SMTP_PERMANENT: Final = 500
# Код, который подставляется, если отказ по адресу пришёл без кода.
_SMTP_REJECTED: Final = 550


@dataclass(slots=True)
class Report:
    """Итог прохода: числа для журнала задачи."""

    sent: int = 0
    retried: int = 0
    failed: int = 0
    skipped: int = 0
    interrupted: int = 0

    def as_dict(self) -> dict[str, int]:
        """Числа для отметки задачи."""
        return {
            "sent": self.sent,
            "retried": self.retried,
            "failed": self.failed,
            "skipped": self.skipped,
            "interrupted": self.interrupted,
        }


@dataclass(frozen=True, slots=True)
class Verdict:
    """Что делать с выпуском после отказа SMTP."""

    retry: bool
    detail: str


def classify(exc: Exception) -> Verdict:
    """Отказ SMTP: повторять или закрывать.

    Повторяется только то, после чего письмо заведомо не принято сервером.
    Отказ по адресу (5xx на получателя или данные) окончателен; отказ
    приветствия, входа и отправителя — нет: это настройка почты, а не
    читатель, и неделя писем не должна сгореть из-за неё за одну минуту.
    """
    if isinstance(exc, aiosmtplib.SMTPConnectError):
        return Verdict(retry=True, detail="smtp_connect")
    if isinstance(exc, aiosmtplib.SMTPRecipientsRefused):
        code = exc.recipients[0].code if exc.recipients else _SMTP_REJECTED
        return Verdict(retry=code < _SMTP_PERMANENT, detail=f"smtp_{code}")
    if isinstance(exc, aiosmtplib.SMTPRecipientRefused | aiosmtplib.SMTPDataError):
        return Verdict(retry=exc.code < _SMTP_PERMANENT, detail=f"smtp_{exc.code}")
    if isinstance(exc, aiosmtplib.SMTPResponseException | aiosmtplib.SMTPNotSupported):
        return Verdict(retry=True, detail=f"smtp_setup_{type(exc).__name__}")
    return Verdict(retry=False, detail=f"unknown_outcome_{type(exc).__name__}"[:120])


def backoff(attempts: int) -> timedelta:
    """Пауза перед следующей попыткой."""
    factor: int = 4 ** max(attempts - 1, 0)
    return BACKOFF_BASE * factor


async def reap(session: AsyncSession, now: datetime) -> int:
    """Закрывает отказом выпуски, чья аренда истекла посреди отправки."""
    result = await session.execute(
        update(DigestDelivery)
        .where(
            DigestDelivery.status == DigestStatus.SENDING,
            DigestDelivery.next_attempt_at <= now,
        )
        .values(status=DigestStatus.FAILED, last_error="interrupted"),
    )
    await session.commit()
    reaped = affected_rows(result)
    if reaped:
        log.warning("digest_interrupted", deliveries=reaped)
    return reaped


async def claim(session: AsyncSession, now: datetime, limit: int = BATCH) -> list[UUID]:
    """Захватывает пачку созревших выпусков и сразу фиксирует захват.

    Время приходит аргументом, а не из `now()` базы: тот же момент решает,
    созрела ли строка у планировщика, и два источника часов разошлись бы.
    """
    due = (
        select(DigestDelivery.id)
        .where(
            DigestDelivery.status == DigestStatus.PENDING,
            DigestDelivery.next_attempt_at <= now,
        )
        .order_by(DigestDelivery.next_attempt_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    claimed = await session.scalars(
        update(DigestDelivery)
        .where(DigestDelivery.id.in_(due.scalar_subquery()))
        .values(
            status=DigestStatus.SENDING,
            attempts=DigestDelivery.attempts + 1,
            next_attempt_at=now + LEASE,
        )
        .returning(DigestDelivery.id),
    )
    ids = list(claimed.all())
    await session.commit()
    return ids


def _reason_to_skip(
    delivery: DigestDelivery,
    user: User | None,
    now: datetime,
) -> str | None:
    """Почему выпуск отправлять не нужно — или `None`, если нужно.

    Согласие и тумблер проверяются второй раз, уже у самой отправки: между
    планированием и письмом читатель мог отписаться, и письмо после отписки
    — ровно то, что обещано не делать.
    """
    if user is None or not may_send(user, user.settings):
        return "consent_withdrawn"
    if now - delivery.scheduled_for > MAX_AGE:
        return "stale"
    return None


async def _process(session: AsyncSession, delivery_id: UUID, report: Report) -> None:
    """Один выпуск: проверить, собрать, отправить, записать итог."""
    delivery = await session.get(DigestDelivery, delivery_id, populate_existing=True)
    if delivery is None or delivery.status is not DigestStatus.SENDING:
        return
    # Читатель перечитывается: отписка могла прийти после захвата пачки.
    user = await session.get(User, delivery.user_id, populate_existing=True)
    now = datetime.now(UTC)
    reason = _reason_to_skip(delivery, user, now)
    if reason is not None or user is None or user.settings is None:
        _settle(delivery, DigestStatus.SKIPPED, reason)
        report.skipped += 1
        await session.commit()
        return

    prefs: UserSettings = user.settings
    entries = await collect_entries(
        session,
        user,
        prefs.digest_sent_at or (delivery.scheduled_for - LOOKBACK),
    )
    if not entries:
        # Письмо «за неделю ничего не вышло» — причина нажать «спам», а
        # следом перестают доходить письма входа и подтверждения адреса.
        _settle(delivery, DigestStatus.SKIPPED, "empty")
        report.skipped += 1
        await session.commit()
        return

    letter = digest_letter(
        user.locale,
        name=user.display_name,
        entries=entries,
        unsubscribe_url=unsubscribe_url(user.id),
    )
    try:
        await send_now(to=user.email, subject=letter.subject, text=letter.text, html=letter.html)
    except Exception as exc:  # noqa: BLE001 — отказ одного адреса не останавливает рассылку
        _apply_failure(delivery, classify(exc), now, report)
        await session.commit()
        return

    _settle(delivery, DigestStatus.SENT, None)
    delivery.sent_at, delivery.entries = now, len(entries)
    prefs.digest_sent_at = now
    report.sent += 1
    await session.commit()


def _apply_failure(
    delivery: DigestDelivery,
    verdict: Verdict,
    now: datetime,
    report: Report,
) -> None:
    """Записывает отказ: повтор по расписанию или окончательный итог."""
    if verdict.retry and delivery.attempts < MAX_ATTEMPTS:
        delivery.status = DigestStatus.PENDING
        delivery.last_error = verdict.detail
        delivery.next_attempt_at = now + backoff(delivery.attempts)
        report.retried += 1
        log.info("digest_retry", detail=verdict.detail, attempts=delivery.attempts)
        return
    _settle(delivery, DigestStatus.FAILED, verdict.detail)
    report.failed += 1
    log.warning("digest_failed", detail=verdict.detail, attempts=delivery.attempts)


def _settle(delivery: DigestDelivery, status: DigestStatus, reason: str | None) -> None:
    """Закрывает выпуск окончательным состоянием."""
    delivery.status = status
    delivery.last_error = reason


async def _crashed(session: AsyncSession, delivery_id: UUID, error: str) -> None:
    """Закрывает отказом выпуск, на котором упал сам код, а не почта.

    Без повтора: падение могло случиться и после того, как письмо ушло, —
    например, на записи итога, — а повтор такого выпуска означал бы второе
    письмо.
    """
    await session.rollback()
    await session.execute(
        update(DigestDelivery)
        .where(DigestDelivery.id == delivery_id, DigestDelivery.status == DigestStatus.SENDING)
        .values(status=DigestStatus.FAILED, last_error=f"crashed_{error}"[:120]),
    )
    await session.commit()


async def drain(
    session: AsyncSession,
    now: datetime | None = None,
    limit: int = BATCH,
) -> Report:
    """Один проход очереди: убрать брошенное, захватить, отправить."""
    moment = now or datetime.now(UTC)
    report = Report(interrupted=await reap(session, moment))
    for delivery_id in await claim(session, moment, limit):
        try:
            await _process(session, delivery_id, report)
        except Exception as exc:
            log.exception("digest_delivery_crashed", delivery_id=str(delivery_id))
            await _crashed(session, delivery_id, type(exc).__name__)
            report.failed += 1
    if report.sent or report.failed or report.retried or report.interrupted:
        log.info("digest_drained", **report.as_dict())
    return report
