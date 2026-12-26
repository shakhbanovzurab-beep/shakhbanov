"""Что сделать, когда переход платежа уже закоммичен: письма и оповещения.

Всё здесь — после коммита и вне транзакции: письмо или Telegram, которые
не ответили, не должны ни откатить выдачу товара, ни задержать ответ банку
дольше его десяти секунд. Поэтому сбой здесь только пишется в журнал.
"""

from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import telegram_events
from app.core.config import settings
from app.core.logging import get_logger
from app.core.mail import deliver
from app.core.telegram_events import Person
from app.features.payments.config import payment_settings
from app.features.payments.downloads import sign_link
from app.features.payments.emails import purchase_letter
from app.features.payments.enums import PaymentKind, PaymentStatus
from app.features.payments.ledger import Effects
from app.features.payments.models import Payment
from app.features.payments.shop import product_title
from app.features.payments.shop_models import Product
from app.features.users.models import User

log = get_logger(__name__)

# Сведения, которые человек обязан увидеть: платёж не двинулся, а деньги,
# возможно, списаны.
ANOMALIES: Final = frozenset({"amount_mismatch", "amount_missing", "payment_id_mismatch"})
_REPORTED: Final = frozenset({PaymentStatus.PAID, PaymentStatus.REFUNDED})
_KOPECKS: Final = 100


def rubles(kopecks: int) -> str:
    """Сумма для человека: «1 500» или «99,50»."""
    whole, cents = divmod(kopecks, _KOPECKS)
    text = f"{whole:,}".replace(",", " ")
    return f"{text},{cents:02d}" if cents else text


async def follow_up(session: AsyncSession, effects: Effects | None) -> None:
    """Письма и оповещения по итогам перехода. Никогда не бросает."""
    if effects is None:
        return
    try:
        await _follow_up(session, effects)
    except Exception as exc:  # noqa: BLE001 — оповещение не должно ломать ответ банку
        log.warning("payment_follow_up_failed", payment_id=str(effects.payment_id), error=repr(exc))


async def _follow_up(session: AsyncSession, effects: Effects) -> None:
    payment = await session.get(Payment, effects.payment_id)
    person = await _payer(session, payment)
    if effects.note in ANOMALIES:
        await telegram_events.report_payment_anomaly(person=person, note=effects.note or "")
    if payment is None or effects.new_status not in _REPORTED:
        return
    await telegram_events.report_payment(
        person=person,
        kind=payment.kind.value,
        status=payment.status.value,
        amount_rub=rubles(payment.amount),
    )
    if payment.kind != PaymentKind.PURCHASE or effects.new_status != PaymentStatus.PAID:
        return
    if effects.granted_purchase is None:
        # Оплачено, но право не выдано: второй платёж за уже купленное или
        # аккаунт удалён. Деньги нужно вернуть — решает человек.
        await telegram_events.report_payment_anomaly(person=person, note="paid_but_not_granted")
        return
    await _send_purchase_letter(session, payment, effects)


async def _payer(session: AsyncSession, payment: Payment | None) -> Person:
    """Кто платил: имя — из аккаунта, если платёж из него, почта — из платежа.

    Пожертвование гостя имени не несёт: форма спрашивает только адрес для чека.
    """
    if payment is None:
        return Person(name=None, email=None, locale="")
    user = await session.get(User, payment.user_id) if payment.user_id else None
    return Person(
        name=user.display_name if user else None,
        email=payment.email or (user.email if user else None),
        locale=payment.locale.value,
    )


async def _send_purchase_letter(session: AsyncSession, payment: Payment, effects: Effects) -> None:
    product = await session.get(Product, payment.product_id) if payment.product_id else None
    if product is None or not payment.email or effects.granted_purchase is None:
        return
    token = sign_link(effects.granted_purchase)
    url = f"{settings.site_url.rstrip('/')}{settings.api_prefix}/payments/downloads/{token}"
    letter = purchase_letter(
        locale=payment.locale,
        title=product_title(product, payment.locale),
        url=url,
        hours=payment_settings.download_link_ttl_hours,
    )
    await deliver(to=payment.email, subject=letter.subject, text=letter.text, html=letter.html)
