"""Судьба платежа для страницы результата `/pay/{id}`.

Читатель возвращается с формы банка раньше, чем доходит уведомление: банк
шлёт его параллельно с переходом. Поэтому незакрытый платёж здесь
сверяется с банком сразу (`reconcile.sync_one`), но не чаще раза в
несколько секунд на платёж — страница опрашивает статус, пока он не итоговый.
"""

from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.features.payments.models import OPEN_STATUSES, Payment
from app.features.payments.reconcile import sync_one
from app.features.payments.schemas import PaymentStatusOut, ProductRef
from app.features.payments.shop import product_title
from app.features.payments.shop_models import Product, Purchase
from app.features.payments.tbank.client import TBankClient, TBankError
from app.features.users.models import User
from app.shared.enums import Locale

log = get_logger(__name__)

# Между сверками одного платежа. Страница опрашивает раз в две-три секунды,
# и без паузы каждый её запрос становился бы запросом в банк.
SYNC_PAUSE: Final = timedelta(seconds=5)


async def payment_status(
    session: AsyncSession,
    payment_id: UUID,
    user: User | None,
    locale: Locale,
    client: TBankClient | None = None,
) -> PaymentStatusOut:
    """Состояние платежа; незакрытый сначала сверяется с банком."""
    payment = await session.get(Payment, payment_id)
    if payment is None:
        raise NotFoundError("Платёж не найден")
    stale = datetime.now(UTC) - payment.updated_at > SYNC_PAUSE
    if payment.status in OPEN_STATUSES and payment.provider_payment_id and stale:
        try:
            await sync_one(session, payment_id, client)
        except TBankError as exc:
            await session.rollback()
            log.info("payment_status_sync_skipped", payment_id=str(payment_id), code=exc.code)
        await session.refresh(payment)
    return await _render(session, payment, user, locale)


async def _render(
    session: AsyncSession,
    payment: Payment,
    user: User | None,
    locale: Locale,
) -> PaymentStatusOut:
    product_ref = None
    purchase_id = None
    if payment.product_id is not None:
        product = await session.get(Product, payment.product_id)
        if product is not None:
            product_ref = ProductRef(
                id=product.id,
                slug=product.slug,
                title=product_title(product, locale),
            )
        if user is not None and user.id == payment.user_id:
            purchase_id = await session.scalar(
                select(Purchase.id).where(
                    Purchase.payment_id == payment.id,
                    Purchase.revoked_at.is_(None),
                ),
            )
    return PaymentStatusOut(
        id=payment.id,
        kind=payment.kind,
        status=payment.status,
        amount=payment.amount,
        created_at=payment.created_at,
        product=product_ref,
        purchase_id=purchase_id,
    )
