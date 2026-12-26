"""Чек 54-ФЗ в запросе Init.

Банк требует `Receipt` в каждом платеже, как только к терминалу подключена
онлайн-касса, и отклоняет платёж, если сумма позиций не равна `Amount`.
Чек здесь всегда из одной позиции на всю сумму: пожертвование или один
материал.

Что ставить в признак предмета расчёта, ставку НДС и систему
налогообложения, документация банка прямо отказывается советовать — это
решение продавца с бухгалтером. Поэтому все три — настройки
(`PAYMENTS_RECEIPT_*`), а не константы кода.
"""

from typing import Any, Final

from app.features.payments.config import payment_settings
from app.features.payments.enums import PaymentKind

# Предел длины наименования позиции в спецификации банка.
_NAME_LIMIT: Final = 128


def receipts_enabled() -> bool:
    """Передаётся ли чек: касса подключена и налогообложение задано."""
    return payment_settings.payments_receipt_taxation is not None


def build_receipt(
    *,
    kind: PaymentKind,
    name: str,
    amount: int,
    email: str,
) -> dict[str, Any] | None:
    """Чек из одной позиции или None, если касса не подключена."""
    taxation = payment_settings.payments_receipt_taxation
    if taxation is None:
        return None
    payment_object = (
        payment_settings.payments_receipt_object_product
        if kind == PaymentKind.PURCHASE
        else payment_settings.payments_receipt_object_donation
    )
    item: dict[str, Any] = {
        "Name": name[:_NAME_LIMIT],
        "Price": amount,
        "Quantity": 1,
        "Amount": amount,
        "Tax": payment_settings.payments_receipt_tax,
        "PaymentMethod": "full_payment",
        "PaymentObject": payment_object,
    }
    # Единица измерения обязательна в ФФД 1.2 и неизвестна ФФД 1.05.
    if payment_settings.payments_receipt_ffd == "1.2":
        item["MeasurementUnit"] = "шт"
    return {"Email": email, "Taxation": taxation, "Items": [item]}
