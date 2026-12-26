"""Подпись Т-Банка и переходы состояний — без базы и сети."""

import pytest

from app.features.payments.enums import PaymentStatus
from app.features.payments.tbank.signing import make_token, verify_token
from app.features.payments.tbank.statuses import can_move, to_status

# Пример запроса из https://developer.tbank.ru/eacq/intro/developer/token.
DOC_INIT = {
    "TerminalKey": "MerchantTerminalKey",
    "Amount": 19200,
    "OrderId": "00000",
    "Description": "Подарочная карта на 1000 рублей",
    "DATA": {"Phone": "+71234567890", "Email": "a@test.com"},
    "Receipt": {"Email": "a@test.ru", "Taxation": "osn", "Items": []},
}
DOC_INIT_TOKEN = "72dd466f8ace0a37a1f740ce5fb78101712bc0665d91a8108c7c8a0ccd426db2"

# Пример уведомления из https://developer.tbank.ru/eacq/intro/developer/notification.
DOC_NOTIFICATION = {
    "TerminalKey": "1234567890DEMO",
    "OrderId": "000000",
    "Success": True,
    "Status": "AUTHORIZED",
    "PaymentId": "0000000",
    "ErrorCode": "0",
    "Amount": "1111",
    "CardId": "000000",
    "Pan": "200000******0000",
    "ExpDate": "1111",
    "RebillId": "000000",
}
DOC_NOTIFICATION_TOKEN = "1c0964277d0213349243065a0d5b838b8e90d2d25f740d0f2767836e710e80c8"


def test_init_token_matches_the_documentation() -> None:
    """Вложенные DATA и Receipt не участвуют, число идёт своими цифрами."""
    assert make_token(DOC_INIT, "11111111111111") == DOC_INIT_TOKEN


def test_notification_token_matches_the_documentation() -> None:
    """Логическое значение подписывается как `true`, а не `True`."""
    assert make_token(DOC_NOTIFICATION, "11111111111") == DOC_NOTIFICATION_TOKEN
    assert verify_token({**DOC_NOTIFICATION, "Token": DOC_NOTIFICATION_TOKEN}, "11111111111")


def test_numbers_as_json_numbers_sign_the_same() -> None:
    """Банк присылает PaymentId и Amount числами — подпись от этого не меняется."""
    as_numbers = {**DOC_NOTIFICATION, "Amount": 1111}
    assert make_token(as_numbers, "11111111111") == DOC_NOTIFICATION_TOKEN


@pytest.mark.parametrize(
    "tampered",
    [
        {"Status": "CONFIRMED"},
        {"Amount": "1"},
        {"Success": False},
        {"Token": ""},
        {"Token": "0" * 64},
    ],
)
def test_any_change_breaks_the_signature(tampered: dict[str, object]) -> None:
    body = {**DOC_NOTIFICATION, "Token": DOC_NOTIFICATION_TOKEN, **tampered}
    assert not verify_token(body, "11111111111")


def test_wrong_password_is_rejected() -> None:
    body = {**DOC_NOTIFICATION, "Token": DOC_NOTIFICATION_TOKEN}
    assert not verify_token(body, "другой пароль")


@pytest.mark.parametrize(
    ("provider", "expected"),
    [
        ("NEW", PaymentStatus.PENDING),
        ("AUTHORIZED", PaymentStatus.AUTHORIZED),
        ("CONFIRMED", PaymentStatus.PAID),
        ("PARTIAL_REFUNDED", PaymentStatus.PARTIALLY_REFUNDED),
        ("REVERSED", PaymentStatus.REFUNDED),
        ("AUTH_FAIL", PaymentStatus.REJECTED),
        ("DEADLINE_EXPIRED", PaymentStatus.CANCELED),
        ("SOMETHING_NEW", None),
    ],
)
def test_bank_statuses_map_to_the_ledger(provider: str, expected: PaymentStatus | None) -> None:
    assert to_status(provider) == expected


def test_payment_only_moves_forward() -> None:
    """Запоздавшее AUTHORIZED не откатывает оплату, отказ не отменяет списание."""
    assert can_move(PaymentStatus.PENDING, PaymentStatus.PAID)
    assert not can_move(PaymentStatus.PAID, PaymentStatus.AUTHORIZED)
    assert not can_move(PaymentStatus.PAID, PaymentStatus.REJECTED)
    assert not can_move(PaymentStatus.PAID, PaymentStatus.PAID)
    assert can_move(PaymentStatus.PAID, PaymentStatus.REFUNDED)
    assert can_move(PaymentStatus.PARTIALLY_REFUNDED, PaymentStatus.REFUNDED)
    assert not can_move(PaymentStatus.REFUNDED, PaymentStatus.PAID)
    assert not can_move(PaymentStatus.CANCELED, PaymentStatus.PAID)
    assert can_move(PaymentStatus.AUTHORIZED, PaymentStatus.REJECTED)
