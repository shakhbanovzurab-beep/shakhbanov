"""Ошибки платёжного слайса: у каждой свой код, по которому форма знает, что сказать."""

from fastapi import status

from app.core.errors import ConflictError, DomainError


class PaymentsDisabledError(DomainError):
    """Приём платежей выключен или терминал не настроен."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "payments_disabled"


class PaymentGatewayError(DomainError):
    """Банк отказал в создании платежа или не ответил.

    Деньги при этом не списаны: формы оплаты читатель ещё не видел.
    """

    status_code = status.HTTP_502_BAD_GATEWAY
    code = "payment_gateway"


class InvalidPaymentError(DomainError):
    """Сумма вне пределов, нет почты для чека, товар не продаётся."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "invalid_payment"


class AlreadyPurchasedError(ConflictError):
    """Материал уже куплен этим читателем — второй платёж не нужен."""

    code = "already_purchased"


class IdempotencyConflictError(ConflictError):
    """Тот же ключ повтора пришёл с другим запросом."""

    code = "idempotency_conflict"


class NotificationRejectedError(DomainError):
    """Уведомление не прошло проверку подписи, терминала или сети."""

    status_code = status.HTTP_403_FORBIDDEN
    code = "notification_rejected"
