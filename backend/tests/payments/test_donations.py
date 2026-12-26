"""Пожертвования: форма, Init, уведомления, повторы, отказы банка, чеки."""

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.payments.config import payment_settings
from app.features.payments.enums import PaymentKind, PaymentStatus
from app.features.payments.models import Payment, PaymentEvent
from tests.conftest import TELEGRAM
from tests.payments.conftest import FakeBank, notify

API = "/api/v1/payments/donations"


async def _donate(
    client: AsyncClient, amount: int = 500, key: str | None = None
) -> dict[str, object]:
    headers = {"Idempotency-Key": key} if key else {}
    response = await client.post(API, json={"amount_rub": amount}, headers=headers)
    assert response.status_code == 201, response.text
    body: dict[str, object] = response.json()
    return body


async def test_config_tells_the_form_what_it_needs(client: AsyncClient, bank: FakeBank) -> None:
    del bank
    body = (await client.get("/api/v1/payments/config")).json()
    assert body["enabled"] is True
    assert body["demo"] is True
    assert body["presets_rub"] == [300, 500, 1000, 3000]
    assert body["email_required"] is False


async def test_donation_goes_to_the_bank_form_and_gets_paid(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    """Сумма в копейках, ссылка банка, оплата по подписанному уведомлению."""
    out = await _donate(client, 500)
    assert out["status"] == "pending"
    assert str(out["payment_url"]).startswith("https://pay.tbank.ru/")
    init = bank.methods("Init")[0]
    assert init["Amount"] == 50_000
    assert init["OrderId"] == out["payment_id"]
    assert init["NotificationURL"].endswith("/api/v1/payments/tbank/notifications")
    assert "Receipt" not in init
    assert "Password" not in init

    # Банк шлёт AUTHORIZED и CONFIRMED одновременно — порядок не гарантирован.
    for status in ("CONFIRMED", "AUTHORIZED"):
        response = await notify(client, bank.notification(str(out["payment_id"]), status))
        assert response.status_code == 200
        assert response.text == "OK"

    payment = await session.scalar(select(Payment))
    assert payment is not None
    await session.refresh(payment)
    assert payment.kind == PaymentKind.DONATION
    assert payment.status == PaymentStatus.PAID
    assert payment.paid_at is not None
    report = next(text for text in TELEGRAM if "Пожертвование" in text)
    # Анонимное пожертвование: ни имени, ни почты, но язык формы известен.
    assert "<b>Имя:</b> —" in report
    assert "<b>Язык:</b> русский" in report
    assert str(payment.id) not in report
    events = (await session.scalars(select(PaymentEvent))).all()
    assert all("Pan" not in event.payload for event in events)


async def test_same_idempotency_key_returns_the_same_payment(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    first = await _donate(client, 300, key="form-attempt-0001")
    second = await _donate(client, 300, key="form-attempt-0001")
    assert first["payment_id"] == second["payment_id"]
    assert len(bank.methods("Init")) == 1
    assert await session.scalar(select(func.count()).select_from(Payment)) == 1

    other = await client.post(
        API,
        json={"amount_rub": 999},
        headers={"Idempotency-Key": "form-attempt-0001"},
    )
    assert other.status_code == 409
    assert other.json()["error"]["code"] == "idempotency_conflict"


@pytest.mark.parametrize("amount", [1, 49, 300_001])
async def test_amount_outside_limits_is_refused(
    client: AsyncClient,
    bank: FakeBank,
    amount: int,
) -> None:
    response = await client.post(API, json={"amount_rub": amount})
    assert response.status_code == 422
    assert bank.methods("Init") == []


async def test_disabled_payments_refuse_before_the_bank(
    client: AsyncClient,
    bank: FakeBank,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(payment_settings, "payments_enabled", False)
    response = await client.post(API, json={"amount_rub": 500})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "payments_disabled"
    assert bank.calls == []


async def test_bank_refusal_fails_the_payment_and_retry_starts_a_new_one(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    """Отказ Init: деньги не списаны, платёж закрыт, новая попытка — новый платёж."""
    bank.reject_init = "1006"
    refused = await client.post(
        API, json={"amount_rub": 500}, headers={"Idempotency-Key": "try-0001"}
    )
    assert refused.status_code == 502
    assert refused.json()["error"]["code"] == "payment_gateway"
    failed = await session.scalar(select(Payment))
    assert failed is not None
    await session.refresh(failed)
    assert failed.status == PaymentStatus.FAILED
    assert failed.error_code == "1006"

    bank.reject_init = None
    retry = await _donate(client, 500, key="try-0002")
    assert retry["payment_id"] != str(failed.id)
    assert retry["status"] == "pending"


async def test_unreachable_bank_is_a_gateway_error(client: AsyncClient, bank: FakeBank) -> None:
    bank.down = True
    response = await client.post(API, json={"amount_rub": 500})
    assert response.status_code == 502


async def test_rejected_card_closes_the_payment(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
) -> None:
    out = await _donate(client)
    body = bank.notification(str(out["payment_id"]), "REJECTED", success=False)
    assert (await notify(client, body)).text == "OK"
    payment = await session.scalar(select(Payment))
    assert payment is not None
    await session.refresh(payment)
    assert payment.status == PaymentStatus.REJECTED
    assert payment.error_code == "1051"


async def test_receipt_requires_email_and_matches_the_amount(
    client: AsyncClient,
    bank: FakeBank,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """С подключённой кассой чек обязателен, а позиции дают ровно сумму платежа."""
    monkeypatch.setattr(payment_settings, "payments_receipt_taxation", "usn_income")
    without_email = await client.post(API, json={"amount_rub": 700})
    assert without_email.status_code == 422

    response = await client.post(API, json={"amount_rub": 700, "email": "donor@example.org"})
    assert response.status_code == 201
    receipt = bank.methods("Init")[0]["Receipt"]
    assert receipt["Email"] == "donor@example.org"
    assert receipt["Taxation"] == "usn_income"
    assert sum(item["Amount"] for item in receipt["Items"]) == 70_000
    assert receipt["Items"][0]["PaymentObject"] == "payment"
