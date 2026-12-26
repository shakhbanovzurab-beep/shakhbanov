"""Перечисления платёжного модуля: вид платежа, его состояние, вид товара."""

from enum import StrEnum


class PaymentKind(StrEnum):
    """Что оплачивается.

    Пожертвование и покупка разделены на уровне строки, а не по признаку
    «есть ли товар»: у них разная бизнес-логика (покупка выдаёт доступ,
    пожертвование — нет), разные чеки и разные строки финансовой сводки.
    """

    DONATION = "donation"
    PURCHASE = "purchase"


class PaymentStatus(StrEnum):
    """Состояние платежа в нашей книге, а не сырой статус банка.

    Банк знает два десятка статусов (`tbank/statuses.py`), бизнесу нужны
    семь: по ним решается, выдавать ли товар и что показывать читателю.
    """

    # Строка заведена, банк о платеже ещё не знает.
    CREATED = "created"
    # Банк выдал ссылку на форму; деньги ещё не списаны.
    PENDING = "pending"
    # Деньги заблокированы на карте, но не списаны. Товар не выдаётся.
    AUTHORIZED = "authorized"
    # Деньги списаны. Единственное состояние, в котором выдаётся товар.
    PAID = "paid"
    PARTIALLY_REFUNDED = "partially_refunded"
    REFUNDED = "refunded"
    # Банк отказал: карта, 3-D Secure, антифрод.
    REJECTED = "rejected"
    # Оплата не состоялась: читатель ушёл с формы, истёк срок ссылки.
    CANCELED = "canceled"
    # Банк не принял сам запрос на создание платежа.
    FAILED = "failed"


class ProductKind(StrEnum):
    """Что за цифровой материал — подпись в карточке и в чеке."""

    SOURCE_CODE = "source_code"
    SCRIPT = "script"
    ARCHIVE = "archive"
    TEMPLATE = "template"
    DATASET = "dataset"
    OTHER = "other"


class EventSource(StrEnum):
    """Откуда пришло сведение о платеже — для журнала и разбора споров."""

    INIT = "init"
    NOTIFICATION = "notification"
    POLL = "poll"
    REFUND = "refund"
    ADMIN = "admin"
