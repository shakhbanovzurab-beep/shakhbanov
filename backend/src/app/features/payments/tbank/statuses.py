"""Статусы банка → состояние платежа в нашей книге.

Список статусов — https://developer.tbank.ru/eacq/intro/developer/operation-statuses.
Колонка «финальный» в документации противоречива (NEW и FORM_SHOWED в ней
финальные, а AUTHORIZED финальный и при этом переходит дальше), поэтому
конечность здесь задаётся смыслом, а не таблицей.

Неизвестный статус не превращается ни во что: он пишется в журнал и не
двигает платёж. Новый статус банка не должен ни выдать товар, ни отменить
оплаченный заказ, пока человек не решил, что он значит.
"""

from typing import Final

from app.features.payments.enums import PaymentStatus

_MAP: Final[dict[str, PaymentStatus]] = {
    "NEW": PaymentStatus.PENDING,
    "FORM_SHOWED": PaymentStatus.PENDING,
    "AUTHORIZING": PaymentStatus.PENDING,
    "PREAUTHORIZING": PaymentStatus.PENDING,
    "3DS_CHECKING": PaymentStatus.PENDING,
    "3DS_CHECKED": PaymentStatus.PENDING,
    "PAY_CHECKING": PaymentStatus.PENDING,
    "AUTHORIZED": PaymentStatus.AUTHORIZED,
    "CONFIRMING": PaymentStatus.AUTHORIZED,
    "CONFIRM_CHECKING": PaymentStatus.AUTHORIZED,
    "CONFIRMED": PaymentStatus.PAID,
    # Возврат в процессе: деньги ещё у нас, товар ещё у покупателя.
    "REVERSING": PaymentStatus.PAID,
    "REFUNDING": PaymentStatus.PAID,
    "ASYNC_REFUNDING": PaymentStatus.PAID,
    "PARTIAL_REVERSED": PaymentStatus.PARTIALLY_REFUNDED,
    "PARTIAL_REFUNDED": PaymentStatus.PARTIALLY_REFUNDED,
    "REVERSED": PaymentStatus.REFUNDED,
    "REFUNDED": PaymentStatus.REFUNDED,
    "REJECTED": PaymentStatus.REJECTED,
    "AUTH_FAIL": PaymentStatus.REJECTED,
    "ATTEMPTS_EXPIRED": PaymentStatus.CANCELED,
    "CANCELED": PaymentStatus.CANCELED,
    "DEADLINE_EXPIRED": PaymentStatus.CANCELED,
}

# Ранг состояния: платёж движется только вперёд. Уведомления приходят не по
# порядку (AUTHORIZED и CONFIRMED банк отправляет одновременно), и запоздавшее
# AUTHORIZED не должно откатить оплаченный заказ назад.
_RANK: Final[dict[PaymentStatus, int]] = {
    PaymentStatus.CREATED: 0,
    PaymentStatus.PENDING: 1,
    PaymentStatus.AUTHORIZED: 2,
    PaymentStatus.PAID: 3,
    PaymentStatus.PARTIALLY_REFUNDED: 4,
    PaymentStatus.REFUNDED: 5,
}
# Неуспешные исходы закрывают платёж, но только пока деньги не списаны:
# отказ банка не может «отменить» уже подтверждённую оплату.
_FAILURES: Final = frozenset({PaymentStatus.REJECTED, PaymentStatus.CANCELED, PaymentStatus.FAILED})
TERMINAL: Final = frozenset({PaymentStatus.REFUNDED, *_FAILURES})


def to_status(provider_status: str) -> PaymentStatus | None:
    """Состояние книги для статуса банка; None — статус не известен."""
    return _MAP.get(provider_status)


def can_move(current: PaymentStatus, target: PaymentStatus) -> bool:
    """Допустим ли переход. Повтор того же состояния переходом не считается."""
    if current == target or current in TERMINAL:
        return False
    if target in _FAILURES:
        return _RANK[current] < _RANK[PaymentStatus.PAID]
    # Второй частичный возврат состояние не меняет — его учитывает сумма
    # `refunded_amount` (`ledger.py`), а не переход.
    return _RANK[target] > _RANK[current]
