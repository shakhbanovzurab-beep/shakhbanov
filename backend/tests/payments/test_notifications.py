"""Защита уведомлений: подпись, терминал, сеть, сумма, повторы, неизвестный заказ."""

from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.payments.enums import PaymentStatus
from app.features.payments.models import Payment, PaymentEvent
from app.features.payments.tbank.signing import make_token
from tests.conftest import TELEGRAM
from tests.payments.conftest import PASSWORD, FakeBank, notify


async def _pending(client: AsyncClient) -> str:
    response = await client.post("/api/v1/payments/donations", json={"amount_rub": 1000})
    assert response.status_code == 201
    payment_id: str = response.json()["payment_id"]
    return payment_id


async def _status(session: AsyncSession, payment_id: str) -> PaymentStatus:
    payment = await session.get(Payment, payment_id)
    assert payment is not None
    await session.refresh(payment)
    return payment.status


async def test_forged_signature_is_rejected(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    payment_id = await _pending(client)
    body = bank.notification(payment_id, "CONFIRMED")
    body["Token"] = make_token(body, "чужой пароль")
    response = await notify(client, body)
    assert response.status_code == 403
    assert await _status(session, payment_id) == PaymentStatus.PENDING


async def test_body_changed_after_signing_is_rejected(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    """Подменённая сумма или статус ломают подпись — даже с настоящим токеном."""
    payment_id = await _pending(client)
    body = bank.notification(payment_id, "REJECTED", success=False)
    body["Status"] = "CONFIRMED"
    assert (await notify(client, body)).status_code == 403
    assert await _status(session, payment_id) == PaymentStatus.PENDING


async def test_foreign_terminal_and_foreign_network_are_rejected(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    payment_id = await _pending(client)
    from_elsewhere = await notify(
        client, bank.notification(payment_id, "CONFIRMED"), ip="203.0.113.7"
    )
    assert from_elsewhere.status_code == 403

    other_terminal = bank.notification(payment_id, "CONFIRMED")
    other_terminal["TerminalKey"] = "OtherShopDEMO"
    other_terminal["Token"] = make_token(other_terminal, PASSWORD)
    assert (await notify(client, other_terminal)).status_code == 403
    assert await _status(session, payment_id) == PaymentStatus.PENDING


async def test_amount_mismatch_never_marks_paid(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    """Подлинное уведомление с другой суммой — разбор человеком, а не оплата."""
    payment_id = await _pending(client)
    response = await notify(client, bank.notification(payment_id, "CONFIRMED", amount=100))
    assert response.text == "OK"
    assert await _status(session, payment_id) == PaymentStatus.PENDING
    note = await session.scalar(select(PaymentEvent.note).where(PaymentEvent.applied.is_(False)))
    assert note == "amount_mismatch"
    assert any("разбора" in text for text in TELEGRAM)


async def test_repeated_notification_is_processed_once(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    """Банк повторяет уведомление, пока не услышит OK: журнал не растёт."""
    payment_id = await _pending(client)
    body = bank.notification(payment_id, "CONFIRMED")
    for _ in range(3):
        assert (await notify(client, body)).text == "OK"
    count = await session.scalar(
        select(func.count()).select_from(PaymentEvent).where(PaymentEvent.source == "notification"),
    )
    assert count == 1
    assert await _status(session, payment_id) == PaymentStatus.PAID


async def test_late_failure_does_not_undo_a_paid_payment(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    payment_id = await _pending(client)
    await notify(client, bank.notification(payment_id, "CONFIRMED"))
    await notify(client, bank.notification(payment_id, "REJECTED", success=False))
    assert await _status(session, payment_id) == PaymentStatus.PAID


async def test_unknown_order_is_acknowledged_without_effect(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    """Подлинное уведомление о чужом заказе: OK, чтобы банк не повторял месяц."""
    payment_id = await _pending(client)
    body = bank.notification(payment_id, "CONFIRMED")
    body["OrderId"] = str(uuid4())
    body["Token"] = make_token(body, PASSWORD)
    response = await notify(client, body)
    assert response.status_code == 200
    assert response.text == "OK"
    assert await _status(session, payment_id) == PaymentStatus.PENDING


async def test_malformed_body_is_a_client_error(client: AsyncClient, bank: FakeBank) -> None:
    del bank
    response = await client.post(
        "/api/v1/payments/tbank/notifications",
        content=b"not json",
        headers={"Content-Type": "application/json", "X-Forwarded-For": "91.194.226.10"},
    )
    assert response.status_code == 400
