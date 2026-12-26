"""Журнал платежей и финансовая сводка для администратора.

Пожертвования и покупки не складываются ни в одной строке сводки: у них
разный налоговый и бухгалтерский смысл, и общий «оборот» вводил бы в
заблуждение того, кто готовит отчётность.
"""

from math import ceil
from typing import Final
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.features.payments.admin_schemas import (
    EventRow,
    MonthRow,
    PaymentDetail,
    PaymentPage,
    PaymentRow,
    PaymentSummary,
    SummaryRow,
)
from app.features.payments.enums import PaymentKind, PaymentStatus
from app.features.payments.models import OPEN_STATUSES, Payment, PaymentEvent

PAGE_SIZE: Final = 50
# Состояния, в которых деньги были списаны хотя бы раз.
_SETTLED: Final = (
    PaymentStatus.PAID,
    PaymentStatus.PARTIALLY_REFUNDED,
    PaymentStatus.REFUNDED,
)
_FAILED: Final = (PaymentStatus.REJECTED, PaymentStatus.CANCELED, PaymentStatus.FAILED)
# Помесячная разбивка — за последний год: дальше сводка становится архивом.
_MONTHS: Final = 12


async def payment_page(
    session: AsyncSession,
    *,
    kind: PaymentKind | None,
    status: PaymentStatus | None,
    page: int,
) -> PaymentPage:
    """Страница журнала, свежие сверху, с фильтром по виду и состоянию."""
    conditions = []
    if kind is not None:
        conditions.append(Payment.kind == kind)
    if status is not None:
        conditions.append(Payment.status == status)
    total = await session.scalar(select(func.count()).select_from(Payment).where(*conditions)) or 0
    rows = await session.scalars(
        select(Payment)
        .where(*conditions)
        .order_by(Payment.created_at.desc(), Payment.id.desc())
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE),
    )
    return PaymentPage(
        items=[PaymentRow.model_validate(payment) for payment in rows.all()],
        total=total,
        page=page,
        pages=max(1, ceil(total / PAGE_SIZE)),
    )


async def payment_detail(session: AsyncSession, payment_id: UUID) -> PaymentDetail:
    """Платёж и все сведения о нём в порядке поступления."""
    payment = await session.get(Payment, payment_id)
    if payment is None:
        raise NotFoundError("Платёж не найден")
    events = await session.scalars(
        select(PaymentEvent)
        .where(PaymentEvent.payment_id == payment_id)
        .order_by(PaymentEvent.created_at, PaymentEvent.id),
    )
    row = PaymentRow.model_validate(payment)
    return PaymentDetail(
        **row.model_dump(),
        comment=payment.comment,
        product_id=payment.product_id,
        user_id=payment.user_id,
        error_message=payment.error_message,
        expires_at=payment.expires_at,
        refunded_at=payment.refunded_at,
        events=[EventRow.model_validate(event) for event in events.all()],
    )


async def summary(session: AsyncSession) -> PaymentSummary:
    """Итоги по видам платежей и помесячно за год."""
    settled = Payment.status.in_(_SETTLED)
    totals = await session.execute(
        select(
            Payment.kind,
            func.count().filter(settled),
            func.coalesce(func.sum(case((settled, Payment.amount), else_=0)), 0),
            func.coalesce(func.sum(case((settled, Payment.refunded_amount), else_=0)), 0),
            func.count().filter(Payment.status.in_(OPEN_STATUSES)),
            func.count().filter(Payment.status.in_(_FAILED)),
        ).group_by(Payment.kind),
    )
    month = func.to_char(func.date_trunc("month", Payment.paid_at), "YYYY-MM")
    months = await session.execute(
        select(
            month,
            Payment.kind,
            func.count(),
            func.sum(Payment.amount - Payment.refunded_amount),
        )
        .where(settled, Payment.paid_at >= func.now() - func.make_interval(0, _MONTHS))
        .group_by(month, Payment.kind)
        .order_by(month.desc(), Payment.kind),
    )
    return PaymentSummary(
        totals=[
            SummaryRow(
                kind=kind,
                paid_count=paid,
                gross=int(gross),
                refunded=int(refunded),
                net=int(gross) - int(refunded),
                open_count=open_count,
                failed_count=failed,
            )
            for kind, paid, gross, refunded, open_count, failed in totals.tuples()
        ],
        months=[
            MonthRow(month=label, kind=kind, paid_count=count, net=int(net or 0))
            for label, kind, count, net in months.tuples()
        ],
    )
