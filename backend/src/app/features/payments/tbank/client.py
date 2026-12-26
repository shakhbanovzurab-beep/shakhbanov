"""Клиент API интернет-эквайринга Т-Банка v2: Init, GetState, Cancel.

Документация — https://developer.tbank.ru/eacq/api; спецификация OpenAPI 1.36.

**Сертификат.** Хосты банка подписаны «Russian Trusted Root CA» Минцифры,
которого нет в наборе certifi: стандартный клиент падает с «self-signed
certificate in certificate chain». Корень лежит рядом
(`russian_trusted_root_ca.pem`, SHA-256 отпечаток D2:6D:2D:02:…:CF:31 сверен
с опубликованным) и добавляется **только** в контекст этого клиента:
доверять государственному корню весь процесс — например, походам новостной
машины за чужими страницами — незачем.

**Ошибки.** Отказ банка приходит ответом 200 с `Success: false` — это
`TBankError` с кодом банка. Сеть, таймаут и 5xx — `TBankError` с
`transient=True`: такой запрос можно повторить, а его исход неизвестен
(банк мог платёж создать). Поэтому повтор Init идёт тем же `OrderId`.
"""

import ssl
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Final

import certifi
import httpx

from app.core.logging import get_logger
from app.features.payments.config import payment_settings
from app.features.payments.tbank.signing import TOKEN_FIELD, make_token

log = get_logger(__name__)

_ROOT_CA: Final = Path(__file__).with_name("russian_trusted_root_ca.pem")
_HTTP_SERVER_ERROR: Final = 500


class TBankError(Exception):
    """Банк отказал или до него не удалось достучаться."""

    def __init__(self, code: str, message: str, *, transient: bool = False) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.transient = transient


@dataclass(frozen=True, slots=True)
class InitResult:
    """Платёж создан: куда отправить покупателя."""

    payment_id: str
    payment_url: str
    status: str


@dataclass(frozen=True, slots=True)
class StateResult:
    """Состояние платежа по данным банка."""

    payment_id: str
    order_id: str
    status: str
    amount: int


@dataclass(frozen=True, slots=True)
class CancelResult:
    """Итог отмены или возврата: сколько было и сколько осталось."""

    status: str
    original_amount: int
    new_amount: int


def _ssl_context() -> ssl.SSLContext:
    """Обычные корни плюс корень Минцифры — для хостов банка."""
    context = ssl.create_default_context(cafile=certifi.where())
    context.load_verify_locations(cafile=str(_ROOT_CA))
    return context


class _Shared:
    """Один HTTP-клиент на процесс: рукопожатие TLS не повторяется на каждый платёж."""

    client: httpx.AsyncClient | None = None


def _shared_client() -> httpx.AsyncClient:
    if _Shared.client is None:
        _Shared.client = httpx.AsyncClient(
            timeout=httpx.Timeout(payment_settings.tbank_timeout_seconds, connect=5.0),
            verify=_ssl_context(),
            follow_redirects=False,
        )
    return _Shared.client


async def close_client() -> None:
    """Закрывает общий клиент при остановке процесса."""
    if _Shared.client is not None:
        await _Shared.client.aclose()
        _Shared.client = None


def _int(value: object) -> int:
    """Сумма из ответа: банк присылает её то числом, то строкой."""
    return int(str(value)) if value is not None else 0


class TBankClient:
    """Подписанные вызовы API. Пароль терминала в лог и в исключения не попадает."""

    def __init__(self, http: httpx.AsyncClient | None = None) -> None:
        self._http = http

    async def init(
        self,
        *,
        order_id: str,
        amount: int,
        description: str,
        urls: tuple[str, str, str],
        redirect_due: datetime,
        language: str,
        data: dict[str, str],
        receipt: dict[str, Any] | None,
    ) -> InitResult:
        """Создаёт платёж и возвращает ссылку на форму оплаты.

        `urls` — адрес уведомлений, страница успеха и страница неудачи.
        Они передаются в каждом платеже и перекрывают настройки терминала:
        адрес зависит от окружения, а кабинет банка один.
        """
        notification_url, success_url, fail_url = urls
        params: dict[str, Any] = {
            "Amount": amount,
            "OrderId": order_id,
            "Description": description,
            "PayType": "O",
            "Language": language,
            "NotificationURL": notification_url,
            "SuccessURL": success_url,
            "FailURL": fail_url,
            "RedirectDueDate": redirect_due.isoformat(timespec="seconds"),
            "DATA": data,
        }
        if receipt is not None:
            params["Receipt"] = receipt
        body = await self._call("Init", params)
        payment_url = str(body.get("PaymentURL") or "")
        if not payment_url.startswith("https://"):
            raise TBankError("no_payment_url", "Банк не вернул ссылку на форму оплаты")
        return InitResult(
            payment_id=str(body["PaymentId"]),
            payment_url=payment_url,
            status=str(body.get("Status") or "NEW"),
        )

    async def get_state(self, payment_id: str) -> StateResult:
        """Текущее состояние платежа — для сверки, когда уведомление не дошло."""
        body = await self._call("GetState", {"PaymentId": payment_id})
        return StateResult(
            payment_id=str(body.get("PaymentId") or payment_id),
            order_id=str(body.get("OrderId") or ""),
            status=str(body.get("Status") or ""),
            amount=_int(body.get("Amount")),
        )

    async def cancel(self, payment_id: str, amount: int | None, request_id: str) -> CancelResult:
        """Отмена или возврат: без суммы — полный, с суммой — частичный.

        `ExternalRequestId` делает повтор запроса безопасным: банк узнаёт
        повтор и не возвращает деньги дважды.
        """
        params: dict[str, Any] = {"PaymentId": payment_id, "ExternalRequestId": request_id}
        if amount is not None:
            params["Amount"] = amount
        body = await self._call("Cancel", params)
        return CancelResult(
            status=str(body.get("Status") or ""),
            original_amount=_int(body.get("OriginalAmount")),
            new_amount=_int(body.get("NewAmount")),
        )

    async def _call(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        terminal = payment_settings.tbank_terminal_key
        if not terminal:
            raise TBankError("not_configured", "Терминал не настроен")
        signed = {"TerminalKey": terminal, **params}
        signed[TOKEN_FIELD] = make_token(signed, payment_settings.password())
        url = f"{payment_settings.tbank_api_url.rstrip('/')}/{method}"
        http = self._http or _shared_client()
        try:
            response = await http.post(url, json=signed)
        except httpx.HTTPError as exc:
            log.warning("tbank_unreachable", method=method, error=type(exc).__name__)
            raise TBankError("network", "Банк не ответил", transient=True) from exc
        if response.status_code >= _HTTP_SERVER_ERROR:
            log.warning("tbank_server_error", method=method, status=response.status_code)
            code = f"http_{response.status_code}"
            raise TBankError(code, "Сбой на стороне банка", transient=True)
        try:
            body: dict[str, Any] = response.json()
        except ValueError as exc:
            raise TBankError("bad_response", "Банк ответил не JSON", transient=True) from exc
        if body.get("Success") is not True or str(body.get("ErrorCode", "0")) != "0":
            code = str(body.get("ErrorCode") or "unknown")
            message = str(body.get("Message") or "Отказ банка")
            log.warning("tbank_rejected", method=method, code=code, message=message)
            raise TBankError(code, message)
        return body
