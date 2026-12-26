"""Книга платежей: единственное место, где меняется состояние платежа.

Уведомление банка, опрос GetState, возврат из админки — все три приходят
сюда и проходят один и тот же путь:

1. строка платежа блокируется (`SELECT … FOR UPDATE`). Банк шлёт AUTHORIZED
   и CONFIRMED одновременно, и без блокировки два обработчика прочитали бы
   одно и то же «ожидает» и оба решили бы, что переход сделали они;
2. сведение пишется в журнал с отпечатком — повтор того же уведомления
   становится пустой операцией;
3. переход проверяется: состояние движется только вперёд
   (`tbank/statuses.can_move`), сумма списания обязана совпасть с суммой
   платежа до копейки, номер платежа банка — с записанным;
4. последствия (выдача и отзыв доступа к материалу) делаются в той же
   транзакции, а письма — после коммита (`Effects`).
"""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.features.payments import fulfillment
from app.features.payments.enums import EventSource, PaymentKind, PaymentStatus
from app.features.payments.models import Payment, PaymentEvent
from app.features.payments.tbank.statuses import can_move, to_status

log = get_logger(__name__)

# Состояния, в которых банк сообщает сумму списания или блокировки. Именно
# её сверяем с суммой заказа: уведомление о возврате несёт другую сумму.
_CHARGED = frozenset({PaymentStatus.AUTHORIZED, PaymentStatus.PAID})


@dataclass(frozen=True, slots=True)
class Fact:
    """Что банк сообщил о платеже — из уведомления, опроса или ответа."""

    source: EventSource
    provider_status: str
    payment_id: str | None = None
    amount: int | None = None
    success: bool | None = None
    error_code: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class Effects:
    """Что сделать после коммита: письма и оповещения не держат транзакцию."""

    payment_id: UUID
    applied: bool = False
    new_status: PaymentStatus | None = None
    granted_purchase: UUID | None = None
    revoked: int = 0
    note: str | None = None


def fingerprint(source: EventSource, payload: dict[str, Any]) -> str:
    """Отпечаток сведения: одинаковое тело — одна строка журнала."""
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(f"{source.value}:{canonical}".encode()).hexdigest()


class Ledger:
    """Переходы состояния платежа под блокировкой строки."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock(self, payment_id: UUID) -> Payment | None:
        """Платёж под блокировкой до конца транзакции."""
        found: Payment | None = await self._session.scalar(
            select(Payment).where(Payment.id == payment_id).with_for_update(),
        )
        return found

    async def apply(self, payment: Payment, fact: Fact) -> Effects:
        """Применяет сведение к заблокированному платежу и пишет журнал."""
        effects = Effects(payment_id=payment.id)
        target = to_status(fact.provider_status)
        effects.note = self._reject_reason(payment, fact, target)
        if effects.note is None and target is not None and can_move(payment.status, target):
            await self._move(payment, target, fact, effects)
        elif effects.note is None:
            effects.note = "unknown_status" if target is None else "no_transition"
        if fact.provider_status and effects.note != "payment_id_mismatch":
            payment.provider_status = fact.provider_status
        await self._journal(payment, fact, effects)
        if effects.note in {"amount_mismatch", "payment_id_mismatch", "unknown_status"}:
            log.warning(
                "payment_fact_rejected",
                payment_id=str(payment.id),
                note=effects.note,
                provider_status=fact.provider_status,
            )
        return effects

    async def note(self, payment: Payment, fact: Fact, note: str) -> None:
        """Пишет сведение в журнал, не двигая платёж: ответ Init, отказ банка."""
        await self._journal(payment, fact, Effects(payment_id=payment.id, note=note))

    @staticmethod
    def _reject_reason(payment: Payment, fact: Fact, target: PaymentStatus | None) -> str | None:
        """Почему сведению нельзя верить — или None, если можно."""
        if fact.payment_id is not None:
            if payment.provider_payment_id is None:
                # Ответ на Init потерялся (таймаут), а платёж у банка создан:
                # номер узнаём из первого подлинного сведения о нём.
                payment.provider_payment_id = fact.payment_id
            elif payment.provider_payment_id != fact.payment_id:
                return "payment_id_mismatch"
        if target in _CHARGED and fact.amount is not None and fact.amount != payment.amount:
            return "amount_mismatch"
        if target in _CHARGED and fact.amount is None:
            return "amount_missing"
        return None

    async def _move(
        self,
        payment: Payment,
        target: PaymentStatus,
        fact: Fact,
        effects: Effects,
    ) -> None:
        now = datetime.now(UTC)
        payment.status = target
        effects.applied = True
        effects.new_status = target
        if target == PaymentStatus.PAID:
            payment.paid_at = payment.paid_at or now
            if payment.kind == PaymentKind.PURCHASE:
                effects.granted_purchase = await fulfillment.grant(self._session, payment)
        elif target == PaymentStatus.REFUNDED:
            payment.refunded_amount = payment.amount
            payment.refunded_at = now
            if payment.kind == PaymentKind.PURCHASE:
                effects.revoked = await fulfillment.revoke(self._session, payment.id)
        elif target == PaymentStatus.PARTIALLY_REFUNDED:
            payment.refunded_at = now
        elif target in {PaymentStatus.REJECTED, PaymentStatus.CANCELED}:
            payment.error_code = fact.error_code or payment.error_code

    async def _journal(self, payment: Payment, fact: Fact, effects: Effects) -> None:
        """Строка журнала; повтор с тем же отпечатком молча пропускается."""
        await self._session.execute(
            pg_insert(PaymentEvent)
            .values(
                payment_id=payment.id,
                source=fact.source,
                provider_status=fact.provider_status or None,
                amount=fact.amount,
                success=fact.success,
                error_code=fact.error_code,
                applied=effects.applied,
                note=effects.note,
                fingerprint=fingerprint(fact.source, fact.payload),
                payload=fact.payload,
            )
            .on_conflict_do_nothing(index_elements=["payment_id", "fingerprint"]),
        )
