"""Push: ключи сервера, настоящие ключи браузера и подменённая служба доставки.

Служба доставки подменяется транспортом httpx, а не функцией отправки:
шифрование, заголовки VAPID и разбор ответа идут настоящие, и тест
расшифровывает тело тем же способом, каким это делает браузер.
"""

import json
import os
import struct
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.notifications.push import dispatch, keys, outbox, service
from app.features.notifications.push.crypto import (
    VapidKeys,
    b64url_encode,
    hkdf,
)
from app.models import User, UserSettings
from app.shared.enums import UserRole

API = "/api/v1/notifications/push"


@dataclass
class Browser:
    """Браузер читателя: его ключи и адрес подписки у службы доставки."""

    private: ec.EllipticCurvePrivateKey
    auth: bytes
    endpoint: str

    @classmethod
    def new(cls, host: str = "fcm.googleapis.com") -> "Browser":
        """Свежий браузер со своей парой ключей."""
        return cls(
            private=ec.generate_private_key(ec.SECP256R1()),
            auth=os.urandom(16),
            endpoint=f"https://{host}/fcm/send/{b64url_encode(os.urandom(24))}",
        )

    @property
    def p256dh(self) -> str:
        """Открытый ключ так, как его отдаёт `PushSubscription.toJSON()`."""
        raw = self.private.public_key().public_bytes(
            Encoding.X962,
            PublicFormat.UncompressedPoint,
        )
        return b64url_encode(raw)

    def subscription(self) -> dict[str, Any]:
        """Тело подписки, которое шлёт кабинет."""
        return {
            "endpoint": self.endpoint,
            "expirationTime": None,
            "keys": {"p256dh": self.p256dh, "auth": b64url_encode(self.auth)},
        }

    def decrypt(self, body: bytes) -> dict[str, Any]:
        """Расшифровывает тело aes128gcm так, как это делает браузер."""
        salt, (_, idlen) = body[:16], struct.unpack("!IB", body[16:21])
        sender_raw = body[21 : 21 + idlen]
        sender = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), sender_raw)
        shared = self.private.exchange(ec.ECDH(), sender)
        mine = self.private.public_key().public_bytes(
            Encoding.X962,
            PublicFormat.UncompressedPoint,
        )
        ikm = hkdf(self.auth, shared, b"WebPush: info\x00" + mine + sender_raw, 32)
        cek = hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
        nonce = hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
        plain = AESGCM(cek).decrypt(nonce, body[21 + idlen :], None)
        assert plain.endswith(b"\x02")
        decoded: dict[str, Any] = json.loads(plain[:-1])
        return decoded


@dataclass
class PushService:
    """Подменённая служба доставки: записывает запросы и отвечает заданным кодом."""

    status: int = 201
    headers: dict[str, str] = field(default_factory=dict)
    requests: list[httpx.Request] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        """Ответ службы на одну отправку."""
        self.requests.append(request)
        return httpx.Response(self.status, headers=self.headers)

    def client(self) -> httpx.AsyncClient:
        """Клиент поверх этой службы."""
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handler))


@pytest.fixture
def vapid(monkeypatch: pytest.MonkeyPatch) -> Iterator[VapidKeys]:
    """Сервер с настроенным push: настоящая пара VAPID."""
    pair, private = VapidKeys.generate()
    monkeypatch.setattr(settings, "vapid_public_key", pair.public)
    monkeypatch.setattr(settings, "vapid_private_key", type(settings.secret_key)(private))
    keys.vapid.cache_clear()
    yield pair
    keys.vapid.cache_clear()


@pytest.fixture
def kicks(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    """Пробуждения воркера: тест не ходит в настоящий брокер."""
    seen: list[datetime] = []

    async def _kick() -> None:
        seen.append(datetime.now(UTC))

    monkeypatch.setattr(outbox, "kick", _kick)
    return seen


@pytest.fixture
def push_service(monkeypatch: pytest.MonkeyPatch, kicks: list[datetime]) -> PushService:
    """Служба доставки, к которой ходят и очередь, и проверочная отправка."""
    del kicks
    fake = PushService()
    factory: Callable[[], httpx.AsyncClient] = fake.client
    monkeypatch.setattr(dispatch, "new_client", factory)
    monkeypatch.setattr(service, "new_client", factory)
    return fake


async def _user(session: AsyncSession, slug: str, name: str) -> User:
    user = User(
        email=f"{slug}@shakhbanov.org",
        display_name=name,
        slug=slug,
        role=UserRole.READER,
        email_verified_at=datetime.now(UTC),
    )
    user.settings = UserSettings()
    session.add(user)
    await session.commit()
    return user


@pytest.fixture
async def reader(session: AsyncSession) -> User:
    """Читатель, который подписывает свой браузер."""
    return await _user(session, "reader", "Читатель")


@pytest.fixture
async def stranger(session: AsyncSession) -> User:
    """Посторонний: на нём проверяется, что чужое не трогается."""
    return await _user(session, "stranger", "Посторонний")
