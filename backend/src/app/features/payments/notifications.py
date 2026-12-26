"""Уведомления банка о платеже (HTTP POST на NotificationURL).

Порядок проверок — от дешёвой к дорогой, и ни одна не опирается на то, что
прислал отправитель, кроме самого тела:

1. сеть отправителя — из списка банка (`TBANK_NOTIFICATION_NETWORKS`);
2. `TerminalKey` — наш;
3. `Token` — подпись паролем терминала, сравнение за постоянное время.

Только после этого тело считается сведением банка и идёт в книгу. Ответ —
`OK` текстом: без него банк повторяет уведомление раз в час сутки, затем
раз в день месяц. Поэтому «OK» отдаётся и на подлинное уведомление о
неизвестном заказе: повтор ничего не исправит, а разбирать его будет
человек по журналу и оповещению.
"""

import ipaddress
from typing import Any, Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.features.payments.config import payment_settings
from app.features.payments.enums import EventSource
from app.features.payments.errors import NotificationRejectedError
from app.features.payments.ledger import Effects, Fact, Ledger
from app.features.payments.tbank.signing import verify_token

log = get_logger(__name__)

# Что из уведомления остаётся в журнале. Маска карты, срок действия,
# идентификаторы карты и рекуррента — персональные и платёжные данные, а
# для разбора судьбы платежа они не нужны.
_KEPT_FIELDS: Final = frozenset(
    {
        "TerminalKey",
        "OrderId",
        "Success",
        "Status",
        "PaymentId",
        "ErrorCode",
        "Amount",
        "Message",
        "Details",
    },
)


def _from_bank(ip: str | None) -> bool:
    """Адрес отправителя входит в сети банка (или проверка снята)."""
    networks = payment_settings.tbank_notification_networks
    if not networks:
        return True
    if ip is None:
        return False
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(address in ipaddress.ip_network(net, strict=False) for net in networks)


def _amount(value: object) -> int | None:
    try:
        return int(str(value)) if value is not None else None
    except ValueError:
        return None


def authenticate(body: dict[str, Any], ip: str | None) -> None:
    """Отклоняет всё, что не доказало происхождение от банка."""
    if not payment_settings.configured:
        raise NotificationRejectedError("Терминал не настроен")
    if not _from_bank(ip):
        log.warning("tbank_notification_foreign_network", ip=ip)
        raise NotificationRejectedError("Отправитель вне сетей банка")
    if body.get("TerminalKey") != payment_settings.tbank_terminal_key:
        log.warning("tbank_notification_foreign_terminal")
        raise NotificationRejectedError("Чужой терминал")
    if not verify_token(body, payment_settings.password()):
        log.warning("tbank_notification_bad_token", order_id=str(body.get("OrderId", ""))[:64])
        raise NotificationRejectedError("Подпись не сошлась")


def to_fact(body: dict[str, Any]) -> Fact:
    """Подлинное уведомление → сведение для книги, без данных карты."""
    payload = {key: value for key, value in body.items() if key in _KEPT_FIELDS}
    success = body.get("Success")
    return Fact(
        source=EventSource.NOTIFICATION,
        provider_status=str(body.get("Status") or ""),
        payment_id=str(body["PaymentId"]) if body.get("PaymentId") is not None else None,
        amount=_amount(body.get("Amount")),
        success=success if isinstance(success, bool) else None,
        error_code=str(body.get("ErrorCode") or "")[:32] or None,
        payload=payload,
    )


async def process(session: AsyncSession, body: dict[str, Any], ip: str | None) -> Effects | None:
    """Проверяет и применяет уведомление. None — заказ нам не известен."""
    authenticate(body, ip)
    try:
        order = UUID(str(body.get("OrderId")))
    except ValueError:
        log.warning("tbank_notification_unknown_order", order_id=str(body.get("OrderId"))[:64])
        return None
    ledger = Ledger(session)
    payment = await ledger.lock(order)
    if payment is None:
        log.warning("tbank_notification_unknown_order", order_id=str(order))
        return None
    effects = await ledger.apply(payment, to_fact(body))
    await session.commit()
    return effects
