"""Сверка с банком: потерянное уведомление, истёкшая ссылка, брошенный Init."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.payments.enums import PaymentKind, PaymentStatus
from app.features.payments.models import Payment
from app.features.payments.reconcile import sweep
from app.features.payments.shop_models import Product, Purchase
from tests.payments.conftest import FakeBank


async def _age(session: AsyncSession, minutes: int) -> None:
    """Состаривает все платежи: сверка не трогает свежие."""
    past = datetime.now(UTC) - timedelta(minutes=minutes)
    await session.execute(update(Payment).values(updated_at=past, created_at=past))
    await session.commit()


async def test_lost_notification_is_recovered_by_the_sweep(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
    product: Product,
    buyer_headers: dict[str, str],
) -> None:
    """Банк списал деньги, уведомление не дошло — сверка выдаёт товар."""
    out = (
        await client.post(
            "/api/v1/payments/purchases",
            json={"product_id": str(product.id)},
            headers=buyer_headers,
        )
    ).json()
    bank.by_order(out["payment_id"]).status = "CONFIRMED"
    await _age(session, 5)

    report = await sweep(session)

    assert (report.checked, report.moved, report.failed) == (1, 1, 0)
    payment = await session.get(Payment, out["payment_id"])
    assert payment is not None
    await session.refresh(payment)
    assert payment.status == PaymentStatus.PAID
    assert await session.scalar(select(func.count()).select_from(Purchase)) == 1


async def test_result_page_asks_the_bank_itself(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    """Читатель вернулся раньше уведомления: страница результата сверяет сама."""
    out = (await client.post("/api/v1/payments/donations", json={"amount_rub": 300})).json()
    bank.by_order(out["payment_id"]).status = "CONFIRMED"
    await _age(session, 1)
    state = (await client.get(f"/api/v1/payments/{out['payment_id']}")).json()
    assert state["status"] == "paid"
    assert len(bank.methods("GetState")) == 1


async def test_expired_link_is_closed_as_canceled(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    out = (await client.post("/api/v1/payments/donations", json={"amount_rub": 300})).json()
    bank.by_order(out["payment_id"]).status = "FORM_SHOWED"
    past = datetime.now(UTC) - timedelta(hours=3)
    await session.execute(update(Payment).values(updated_at=past, created_at=past, expires_at=past))
    await session.commit()

    await sweep(session)

    payment = await session.get(Payment, out["payment_id"])
    assert payment is not None
    await session.refresh(payment)
    assert payment.status == PaymentStatus.CANCELED


async def test_payment_still_on_the_form_waits(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    out = (await client.post("/api/v1/payments/donations", json={"amount_rub": 300})).json()
    bank.by_order(out["payment_id"]).status = "FORM_SHOWED"
    await _age(session, 5)
    report = await sweep(session)
    assert report.moved == 0
    payment = await session.get(Payment, out["payment_id"])
    assert payment is not None
    await session.refresh(payment)
    assert payment.status == PaymentStatus.PENDING


async def test_row_without_bank_answer_is_closed_after_two_hours(
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    del bank
    stale = Payment(kind=PaymentKind.DONATION, amount=30_000, description="Поддержка")
    session.add(stale)
    await session.commit()
    await _age(session, 180)
    await sweep(session)
    await session.refresh(stale)
    assert stale.status == PaymentStatus.FAILED
    assert stale.error_code == "init_lost"


async def test_unreachable_bank_leaves_payments_for_the_next_pass(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    out = (await client.post("/api/v1/payments/donations", json={"amount_rub": 300})).json()
    await _age(session, 5)
    bank.down = True
    report = await sweep(session)
    assert report.failed == 1
    payment = await session.get(Payment, out["payment_id"])
    assert payment is not None
    await session.refresh(payment)
    assert payment.status == PaymentStatus.PENDING
