"""Оснастка платёжных тестов: поддельный банк, поддельное хранилище, товар.

Банк поддельный, но строгий: каждый наш запрос он проверяет подписью тем же
алгоритмом, что настоящий (`verify_token`), и отвечает в формате API v2.
Уведомления он подписывает сам — тест не может «забыть» подпись и всё равно
получить зелёный результат.
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import httpx
import pytest
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.payments import storage as storage_module
from app.features.payments.config import payment_settings
from app.features.payments.enums import ProductKind
from app.features.payments.shop_models import Product, ProductPost
from app.features.payments.tbank import client as client_module
from app.features.payments.tbank.signing import make_token, verify_token
from app.models import Post, User
from app.shared.enums import UserRole
from tests.conftest import as_user, make_post

TERMINAL = "1234567890DEMO"
PASSWORD = "test-terminal-password"
PASSWORD_SECRET = SecretStr(PASSWORD)
BANK_IP = "91.194.226.10"
NOTIFY = "/api/v1/payments/tbank/notifications"


@dataclass
class BankPayment:
    """Платёж на стороне поддельного банка."""

    payment_id: str
    order_id: str
    amount: int
    status: str = "NEW"
    remaining: int = 0


@dataclass
class FakeBank:
    """Терминал Т-Банка в памяти: Init, GetState, Cancel и уведомления."""

    payments: dict[str, BankPayment] = field(default_factory=dict)
    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    reject_init: str | None = None
    down: bool = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("банк недоступен", request=request)
        method = request.url.path.rsplit("/", 1)[-1]
        body: dict[str, Any] = json.loads(request.content)
        self.calls.append((method, body))
        if body.get("TerminalKey") != TERMINAL or not verify_token(body, PASSWORD):
            return self._error("204", "Неверный токен")
        routes = {"Init": self._init, "GetState": self._getstate, "Cancel": self._cancel}
        return routes[method](body)

    def by_order(self, order_id: UUID | str) -> BankPayment:
        return next(p for p in self.payments.values() if p.order_id == str(order_id))

    def methods(self, name: str) -> list[dict[str, Any]]:
        return [body for method, body in self.calls if method == name]

    def notification(
        self,
        order_id: UUID | str,
        status: str,
        *,
        amount: int | None = None,
        success: bool = True,
    ) -> dict[str, Any]:
        """Подписанное уведомление, как его шлёт банк, с данными карты."""
        payment = self.by_order(order_id)
        body: dict[str, Any] = {
            "TerminalKey": TERMINAL,
            "OrderId": payment.order_id,
            "Success": success,
            "Status": status,
            "PaymentId": int(payment.payment_id),
            "ErrorCode": "0" if success else "1051",
            "Amount": payment.amount if amount is None else amount,
            "CardId": 322264,
            "Pan": "430000******0777",
            "ExpDate": "1230",
        }
        body["Token"] = make_token(body, PASSWORD)
        return body

    @staticmethod
    def _error(code: str, message: str) -> httpx.Response:
        return httpx.Response(200, json={"Success": False, "ErrorCode": code, "Message": message})

    def _init(self, body: dict[str, Any]) -> httpx.Response:
        if self.reject_init:
            return self._error(self.reject_init, "Отказ банка")
        payment_id = str(7_000_000 + len(self.payments))
        amount = int(body["Amount"])
        self.payments[payment_id] = BankPayment(
            payment_id, body["OrderId"], amount, remaining=amount
        )
        return httpx.Response(
            200,
            json={
                "Success": True,
                "ErrorCode": "0",
                "TerminalKey": TERMINAL,
                "Status": "NEW",
                "PaymentId": payment_id,
                "OrderId": body["OrderId"],
                "Amount": amount,
                "PaymentURL": f"https://pay.tbank.ru/new/{payment_id}",
            },
        )

    def _getstate(self, body: dict[str, Any]) -> httpx.Response:
        payment = self.payments[str(body["PaymentId"])]
        return httpx.Response(
            200,
            json={
                "Success": True,
                "ErrorCode": "0",
                "Status": payment.status,
                "PaymentId": payment.payment_id,
                "OrderId": payment.order_id,
                "Amount": payment.amount,
            },
        )

    def _cancel(self, body: dict[str, Any]) -> httpx.Response:
        payment = self.payments[str(body["PaymentId"])]
        original = payment.remaining
        value = int(body.get("Amount", original))
        payment.remaining = original - value
        payment.status = "REFUNDED" if payment.remaining == 0 else "PARTIAL_REFUNDED"
        return httpx.Response(
            200,
            json={
                "Success": True,
                "ErrorCode": "0",
                "Status": payment.status,
                "OriginalAmount": original,
                "NewAmount": payment.remaining,
                "PaymentId": payment.payment_id,
                "OrderId": payment.order_id,
            },
        )


@dataclass
class FakeStorage:
    """Закрытая корзина в памяти."""

    objects: dict[str, bytes] = field(default_factory=dict)

    async def upload_fileobj(self, fileobj: Any, bucket: str, key: str, **_: Any) -> None:
        self.objects[f"{bucket}/{key}"] = fileobj.read()

    async def delete_object(self, *, Bucket: str, Key: str) -> None:  # noqa: N803 — API S3
        self.objects.pop(f"{Bucket}/{Key}", None)

    async def generate_presigned_url(self, _: str, **kwargs: Any) -> str:
        params = kwargs["Params"]
        return f"https://s3.test/{params['Bucket']}/{params['Key']}?expires={kwargs['ExpiresIn']}"


@pytest.fixture
def bank(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeBank]:
    """Включает платежи на поддельном терминале."""
    fake = FakeBank()
    monkeypatch.setattr(payment_settings, "payments_enabled", True)
    monkeypatch.setattr(payment_settings, "tbank_terminal_key", TERMINAL)
    monkeypatch.setattr(payment_settings, "tbank_password", PASSWORD_SECRET)
    monkeypatch.setattr(payment_settings, "payments_receipt_taxation", None)
    monkeypatch.setattr(payment_settings, "s3_private_bucket", "private")
    http = httpx.AsyncClient(transport=httpx.MockTransport(fake.handler))
    monkeypatch.setattr(client_module._Shared, "client", http)
    yield fake
    monkeypatch.setattr(client_module._Shared, "client", None)


@pytest.fixture
def files(monkeypatch: pytest.MonkeyPatch) -> FakeStorage:
    """Подменяет клиент S3 у файлов товаров."""
    fake = FakeStorage()
    monkeypatch.setattr(payment_settings, "s3_private_bucket", "private")

    async def _client() -> FakeStorage:
        return fake

    monkeypatch.setattr(storage_module, "bucket_client", _client)
    return fake


@pytest.fixture
async def reader(session: AsyncSession) -> User:
    """Читатель с аккаунтом — покупатель."""
    user = User(
        email="buyer@example.org", display_name="Покупатель", slug="buyer", role=UserRole.READER
    )
    session.add(user)
    await session.commit()
    return user


@pytest.fixture
async def article(session: AsyncSession, author: User) -> Post:
    """Статья «Линейная регрессия», у которой продаётся код."""
    return await make_post(
        session, author, slug="lineynaya-regressiya", title_ru="Линейная регрессия"
    )


@pytest.fixture
async def product(session: AsyncSession, article: Post, files: FakeStorage) -> Product:
    """Код к статье: включён, с файлом, привязан к статье."""
    item = Product(
        slug="linreg-code",
        kind=ProductKind.SOURCE_CODE,
        title_ru="Код линейной регрессии",
        summary_ru="Ноутбук и скрипты из статьи",
        price=49_000,
        is_active=True,
        file_key="products/linreg/code.zip",
        file_name="linreg.zip",
        file_size=1024,
    )
    files.objects["private/products/linreg/code.zip"] = b"zip"
    session.add(item)
    await session.flush()
    session.add(ProductPost(product_id=item.id, post_id=article.id))
    await session.commit()
    return item


async def notify(client: AsyncClient, body: dict[str, Any], ip: str = BANK_IP) -> httpx.Response:
    """Доставляет уведомление так, как его доставил бы банк через Caddy."""
    return await client.post(NOTIFY, json=body, headers={"X-Forwarded-For": ip})


@pytest.fixture
async def buyer_headers(reader: User) -> dict[str, str]:
    """Заголовки покупателя."""
    return as_user(reader)
