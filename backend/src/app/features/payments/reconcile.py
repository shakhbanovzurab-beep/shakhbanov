"""Сверка с банком: GetState для платежей, о которых уведомление не дошло.

Уведомление — основной путь, но не единственный: сеть, перезапуск API в
момент доставки, неверный адрес в настройках терминала. Сверка закрывает эти
дыры двумя способами:

- страница результата спрашивает судьбу своего платежа (`sync_one`), и
  читатель, вернувшийся с формы раньше уведомления, видит итог сразу;
- задача воркера раз в десять минут обходит незакрытые платежи (`sweep`).

Сверка идёт тем же путём, что уведомление (`Ledger.apply`), — с той же
проверкой суммы и номера. Ответ GetState подписью не снабжён, но он пришёл
по TLS от банка на наш подписанный запрос, а не от постороннего.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.features.payments.aftermath import follow_up
from app.features.payments.enums import EventSource, PaymentStatus
from app.features.payments.ledger import Effects, Fact, Ledger
from app.features.payments.models import OPEN_STATUSES, Payment
from app.features.payments.tbank.client import TBankClient, TBankError

log = get_logger(__name__)

# Платёж моложе этого не опрашивается: читатель ещё на форме, а уведомление
# придёт само. Опрос раньше — пустая нагрузка на банк.
SETTLE_DELAY: Final = timedelta(minutes=2)
# Сколько платежей обходит один проход: очередь не должна держать воркер.
SWEEP_BATCH: Final = 50
# Строка без номера банка (Init не ответил) старше этого считается брошенной.
ABANDONED_AFTER: Final = timedelta(hours=2)
# Статусы банка «форма ещё открыта». После срока ссылки они значат, что
# оплаты не будет: банк сообщает DEADLINE_EXPIRED только по отдельной просьбе.
_STILL_ON_FORM: Final = frozenset({"NEW", "FORM_SHOWED"})
_LINK_GRACE: Final = timedelta(minutes=15)


@dataclass(frozen=True, slots=True)
class SweepReport:
    """Итог прохода: сколько опрошено, сколько сдвинулось, сколько не ответило."""

    checked: int
    moved: int
    failed: int


async def sync_one(
    session: AsyncSession,
    payment_id: UUID,
    client: TBankClient | None = None,
) -> Effects | None:
    """Спрашивает банк о платеже и применяет ответ. None — спрашивать нечего."""
    ledger = Ledger(session)
    payment = await session.get(Payment, payment_id)
    if payment is None or payment.status not in OPEN_STATUSES:
        return None
    provider_payment_id = payment.provider_payment_id
    if provider_payment_id is None:
        await _close_abandoned(session, ledger, payment_id)
        return None
    # Транзакция не держится открытой на время похода в банк: ожидание ответа
    # по сети упёрлось бы в `idle_in_transaction_session_timeout`.
    await session.commit()
    state = await (client or TBankClient()).get_state(provider_payment_id)
    locked = await ledger.lock(payment_id)
    if locked is None:
        return None
    provider_status = state.status
    deadline = (locked.expires_at or locked.created_at) + _LINK_GRACE
    if provider_status in _STILL_ON_FORM and datetime.now(UTC) > deadline:
        provider_status = "DEADLINE_EXPIRED"
    fact = Fact(
        source=EventSource.POLL,
        provider_status=provider_status,
        payment_id=state.payment_id,
        amount=state.amount,
        payload={"Status": state.status, "Amount": state.amount, "PaymentId": state.payment_id},
    )
    effects = await ledger.apply(locked, fact)
    await session.commit()
    await follow_up(session, effects)
    return effects


async def _close_abandoned(session: AsyncSession, ledger: Ledger, payment_id: UUID) -> None:
    """Строка без ответа банка дольше двух часов — платежа не было."""
    locked = await ledger.lock(payment_id)
    if locked is None or locked.status != PaymentStatus.CREATED:
        return
    if datetime.now(UTC) - locked.created_at < ABANDONED_AFTER:
        return
    locked.status = PaymentStatus.FAILED
    locked.error_code = locked.error_code or "init_lost"
    await session.commit()


async def sweep(session: AsyncSession, client: TBankClient | None = None) -> SweepReport:
    """Обходит незакрытые платежи старше `SETTLE_DELAY`, самые давние первыми."""
    cutoff = datetime.now(UTC) - SETTLE_DELAY
    due = (
        await session.scalars(
            select(Payment.id)
            .where(Payment.status.in_(OPEN_STATUSES), Payment.updated_at < cutoff)
            .order_by(Payment.updated_at)
            .limit(SWEEP_BATCH),
        )
    ).all()
    moved = failed = 0
    for payment_id in due:
        try:
            effects = await sync_one(session, payment_id, client)
        except TBankError as exc:
            await session.rollback()
            failed += 1
            log.warning("payment_sync_failed", payment_id=str(payment_id), code=exc.code)
            continue
        if effects is not None and effects.applied:
            moved += 1
        else:
            await _touch(session, payment_id)
    return SweepReport(checked=len(due), moved=moved, failed=failed)


async def _touch(session: AsyncSession, payment_id: UUID) -> None:
    """Отодвигает платёж в конец очереди сверки, чтобы не опрашивать его подряд."""
    payment = await session.get(Payment, payment_id)
    if payment is not None and payment.status in OPEN_STATUSES:
        payment.updated_at = datetime.now(UTC)
        await session.commit()
