"""Оформление платежа: пожертвование или покупка → Init в банке → ссылка на форму.

Порядок важен. Строка платежа сначала **коммитится**, и только потом идёт
запрос в банк: если ответ Init потеряется (таймаут), платёж у банка может
оказаться созданным, и его уведомление найдёт нашу строку по `OrderId`.
Обратный порядок оставил бы деньги без заказа.

Повторы. Форма шлёт ключ `Idempotency-Key`: двойной клик и повтор после
обрыва сети находят тот же платёж. Кнопка «Купить», нажатая снова без
ключа, отдаёт ещё живую ссылку на уже начатую оплату того же материала,
а не создаёт второй платёж.
"""

from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import NotFoundError
from app.features.payments.config import payment_settings
from app.features.payments.enums import EventSource, PaymentKind, PaymentStatus
from app.features.payments.errors import (
    IdempotencyConflictError,
    InvalidPaymentError,
    PaymentGatewayError,
    PaymentsDisabledError,
)
from app.features.payments.ledger import Fact, Ledger
from app.features.payments.models import Payment
from app.features.payments.schemas import CheckoutOut, DonationIn, PurchaseIn
from app.features.payments.shop import owns_product, product_title, sellable_product
from app.features.payments.tbank.client import TBankClient, TBankError
from app.features.payments.tbank.receipt import build_receipt, receipts_enabled
from app.features.posts.models import Post
from app.features.users.models import User
from app.shared.enums import Locale

DONATION_DESCRIPTION: Final = "Поддержка проекта shakhbanov.org"
# Сколько ещё должна жить ссылка, чтобы отдать её повторно: на минуте до
# истечения читатель не успеет ввести карту и пройти 3-D Secure.
_REUSE_MARGIN: Final = timedelta(minutes=5)
_KOPECKS: Final = 100


def _urls(payment: Payment) -> tuple[str, str, str]:
    """Адрес уведомлений и страницы возврата — свои у каждого окружения."""
    site = settings.site_url.rstrip("/")
    result = f"{site}/pay/{payment.id}"
    return (
        f"{site}{settings.api_prefix}/payments/tbank/notifications",
        f"{result}?result=success",
        f"{result}?result=fail",
    )


def _out(payment: Payment) -> CheckoutOut:
    return CheckoutOut(
        payment_id=payment.id,
        status=payment.status,
        payment_url=payment.payment_url if payment.status == PaymentStatus.PENDING else None,
    )


def _require_accepting() -> None:
    if not payment_settings.accepting:
        raise PaymentsDisabledError("Приём платежей временно выключен")


class Checkout:
    """Заводит платёж и получает для него форму оплаты в банке."""

    def __init__(self, session: AsyncSession, client: TBankClient | None = None) -> None:
        self._session = session
        self._client = client or TBankClient()
        self._ledger = Ledger(session)

    async def donate(
        self,
        form: DonationIn,
        user: User | None,
        locale: Locale,
        key: str | None,
    ) -> CheckoutOut:
        """Пожертвование: сумма в пределах, почта — если нужна для чека."""
        _require_accepting()
        low, high = payment_settings.donation_min_rub, payment_settings.donation_max_rub
        if not low <= form.amount_rub <= high:
            raise InvalidPaymentError(f"Сумма должна быть от {low} до {high} ₽")
        email = str(form.email) if form.email else (user.email if user else None)
        if receipts_enabled() and not email:
            raise InvalidPaymentError("Укажите почту — на неё придёт чек")
        payment = Payment(
            kind=PaymentKind.DONATION,
            amount=form.amount_rub * _KOPECKS,
            description=DONATION_DESCRIPTION,
            locale=locale,
            user_id=user.id if user else None,
            email=email,
            comment=form.comment or None,
            idempotency_key=key,
        )
        return await self._open(payment, DONATION_DESCRIPTION)

    async def purchase(
        self,
        form: PurchaseIn,
        user: User,
        locale: Locale,
        key: str | None,
    ) -> CheckoutOut:
        """Покупка материала: только для аккаунта и только того, что продаётся."""
        _require_accepting()
        product = await sellable_product(self._session, form.product_id)
        if product is None:
            raise NotFoundError("Материал не продаётся")
        await owns_product(self._session, user.id, product.id, raise_if_owned=True)
        reusable = await self._reusable(user, product.id)
        if reusable is not None and key is None:
            return _out(reusable)
        title = product_title(product, locale)
        post_id = None
        if form.post_slug:
            post_id = await self._session.scalar(select(Post.id).where(Post.slug == form.post_slug))
        payment = Payment(
            kind=PaymentKind.PURCHASE,
            amount=product.price,
            description=title[:140],
            locale=locale,
            user_id=user.id,
            email=user.email,
            product_id=product.id,
            post_id=post_id,
            idempotency_key=key,
        )
        return await self._open(payment, title)

    async def _reusable(self, user: User, product_id: object) -> Payment | None:
        """Ещё живая ссылка на начатую оплату того же материала."""
        found: Payment | None = await self._session.scalar(
            select(Payment)
            .where(
                Payment.user_id == user.id,
                Payment.product_id == product_id,
                Payment.status == PaymentStatus.PENDING,
                Payment.expires_at > datetime.now(UTC) + _REUSE_MARGIN,
            )
            .order_by(Payment.created_at.desc())
            .limit(1),
        )
        return found

    async def _same_request(self, payment: Payment) -> Payment | None:
        """Платёж, уже заведённый тем же ключом повтора."""
        if payment.idempotency_key is None:
            return None
        found: Payment | None = await self._session.scalar(
            select(Payment).where(Payment.idempotency_key == payment.idempotency_key),
        )
        if found is None:
            return None
        same = (found.kind, found.amount, found.user_id, found.product_id) == (
            payment.kind,
            payment.amount,
            payment.user_id,
            payment.product_id,
        )
        if not same:
            raise IdempotencyConflictError("Ключ повтора уже использован для другого платежа")
        return found

    async def _open(self, payment: Payment, item_name: str) -> CheckoutOut:
        existing = await self._same_request(payment)
        if existing is not None:
            return _out(existing)
        self._session.add(payment)
        try:
            async with self._session.begin_nested():
                await self._session.flush()
        except IntegrityError:
            # Тот же ключ пришёл одновременно со вторым запросом: тот успел первым.
            self._session.expunge(payment)
            again = await self._same_request(payment)
            if again is None:
                raise
            return _out(again)
        await self._session.commit()
        return await self._init(payment, item_name)

    async def _init(self, payment: Payment, item_name: str) -> CheckoutOut:
        expires = datetime.now(UTC) + timedelta(minutes=payment_settings.payments_link_ttl_minutes)
        receipt = None
        if payment.email:
            receipt = build_receipt(
                kind=payment.kind,
                name=item_name,
                amount=payment.amount,
                email=payment.email,
            )
        try:
            result = await self._client.init(
                order_id=payment.order_id,
                amount=payment.amount,
                description=payment.description,
                urls=_urls(payment),
                redirect_due=expires,
                language="en" if payment.locale == Locale.EN else "ru",
                data={"Kind": payment.kind.value},
                receipt=receipt,
            )
        except TBankError as exc:
            await self._fail(payment, exc)
            raise PaymentGatewayError(
                "Банк не принял платёж. Деньги не списаны — попробуйте ещё раз",
            ) from exc
        locked = await self._ledger.lock(payment.id) or payment
        locked.payment_url = result.payment_url
        locked.expires_at = expires
        fact = Fact(
            source=EventSource.INIT,
            provider_status=result.status,
            payment_id=result.payment_id,
            payload={"PaymentId": result.payment_id, "Status": result.status},
        )
        await self._ledger.apply(locked, fact)
        await self._session.commit()
        return _out(locked)

    async def _fail(self, payment: Payment, exc: TBankError) -> None:
        locked = await self._ledger.lock(payment.id) or payment
        if locked.status == PaymentStatus.CREATED:
            locked.status = PaymentStatus.FAILED
            locked.error_code = exc.code[:32]
            locked.error_message = exc.message[:255]
        payload: dict[str, object] = {"ErrorCode": exc.code, "Message": exc.message}
        fact = Fact(
            source=EventSource.INIT,
            provider_status="",
            error_code=exc.code[:32],
            payload=payload,
        )
        await self._ledger.note(locked, fact, "init_failed")
        await self._session.commit()
