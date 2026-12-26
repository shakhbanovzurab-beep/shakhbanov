"""Выдача и отзыв доступа к купленному материалу.

Вызывается только из книги (`ledger.py`) и только при переходе в «оплачен»
или «возвращён» — то есть под блокировкой строки платежа и после проверки
подписи и суммы. Других путей выдать товар нет: ни эндпоинт, ни страница
результата, ни админка не создают `Purchase` сами.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import affected_rows
from app.core.logging import get_logger
from app.features.payments.models import Payment
from app.features.payments.shop_models import Purchase

log = get_logger(__name__)


async def grant(session: AsyncSession, payment: Payment) -> UUID | None:
    """Заводит право на скачивание; повтор для того же платежа ничего не делает.

    Конфликт возможен по двум ключам: тот же платёж (повторное уведомление)
    и уже действующая покупка того же материала (читатель оплатил его дважды
    из двух вкладок). Во втором случае деньги списаны, а второе право не
    нужно — платёж остаётся оплаченным, и администратор видит его в журнале
    с пометкой для возврата.
    """
    if payment.user_id is None or payment.product_id is None:
        # Аккаунт удалён между оплатой и уведомлением: выдавать некому.
        log.warning("purchase_without_owner", payment_id=str(payment.id))
        return None
    granted: UUID | None = await session.scalar(
        pg_insert(Purchase)
        .values(user_id=payment.user_id, product_id=payment.product_id, payment_id=payment.id)
        .on_conflict_do_nothing()
        .returning(Purchase.id),
    )
    if granted is None:
        log.warning("purchase_not_granted_duplicate", payment_id=str(payment.id))
    return granted


async def revoke(session: AsyncSession, payment_id: UUID) -> int:
    """Отзывает право после полного возврата денег."""
    result = await session.execute(
        update(Purchase)
        .where(Purchase.payment_id == payment_id, Purchase.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC)),
    )
    return affected_rows(result)
