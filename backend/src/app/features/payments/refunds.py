"""Возврат денег из админки: полный или частичный (метод Cancel банка).

Полный возврат покупки отзывает доступ к материалу (`fulfillment.revoke`
через книгу); частичный — нет: это скидка задним числом, а не отказ от
покупки. Повтор нажатия безопасен: `ExternalRequestId` строится из
состояния платежа, и банк узнаёт повтор того же возврата.

Возврат, сделанный мимо сайта — в кабинете банка, — придёт уведомлением
REFUNDED или PARTIAL_REFUNDED и пройдёт через ту же книгу; сумму частичного
возврата в таком случае знает только банк, и в журнале остаётся пометка.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.features.payments.aftermath import follow_up
from app.features.payments.enums import EventSource, PaymentStatus
from app.features.payments.ledger import Fact, Ledger
from app.features.payments.models import Payment
from app.features.payments.tbank.client import TBankClient, TBankError

log = get_logger(__name__)

_REFUNDABLE = frozenset({PaymentStatus.PAID, PaymentStatus.PARTIALLY_REFUNDED})


async def refund(
    session: AsyncSession,
    payment_id: UUID,
    amount: int | None,
    *,
    actor_id: UUID,
    client: TBankClient | None = None,
) -> Payment:
    """Возвращает `amount` копеек (None — весь остаток) и записывает итог."""
    payment = await session.get(Payment, payment_id)
    if payment is None:
        raise NotFoundError("Платёж не найден")
    if payment.status not in _REFUNDABLE or payment.provider_payment_id is None:
        raise ConflictError("Вернуть можно только оплаченный платёж", code="not_refundable")
    remaining = payment.amount - payment.refunded_amount
    value = remaining if amount is None else amount
    if not 0 < value <= remaining:
        raise ConflictError(f"Вернуть можно от 1 копейки до {remaining} копеек", code="bad_refund")
    full_cancel = value == payment.amount
    request_id = f"refund:{payment.id}:{payment.refunded_amount}:{value}"
    provider_payment_id = payment.provider_payment_id
    await session.commit()
    try:
        result = await (client or TBankClient()).cancel(
            provider_payment_id,
            None if full_cancel else value,
            request_id,
        )
    except TBankError as exc:
        log.warning("payment_refund_failed", payment_id=str(payment_id), code=exc.code)
        raise ConflictError(
            f"Банк не выполнил возврат: {exc.message}", code="refund_failed"
        ) from exc

    ledger = Ledger(session)
    locked = await ledger.lock(payment_id)
    if locked is None:
        raise NotFoundError("Платёж не найден")
    # NewAmount — сколько осталось списанным после операции.
    locked.refunded_amount = min(locked.amount, max(0, locked.amount - result.new_amount))
    fact = Fact(
        source=EventSource.REFUND,
        provider_status=result.status,
        payment_id=provider_payment_id,
        payload={
            "Status": result.status,
            "OriginalAmount": result.original_amount,
            "NewAmount": result.new_amount,
            "RequestId": request_id,
            "Actor": str(actor_id),
        },
    )
    effects = await ledger.apply(locked, fact)
    await session.commit()
    await follow_up(session, effects)
    log.info("payment_refunded", payment_id=str(payment_id), amount=value, status=result.status)
    return locked
