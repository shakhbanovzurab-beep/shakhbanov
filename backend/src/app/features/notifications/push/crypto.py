"""Шифрование сообщения (RFC 8291) и подпись отправителя VAPID (RFC 8292).

Своя реализация, а не `pywebpush`, по одной причине: та ходит в сеть через
синхронный `requests`, и каждая отправка заняла бы поток воркера на время
ответа службы доставки. Здесь только сборка байтов — примитивы (ECDH,
HKDF на HMAC, AES-GCM, ES256) берутся из `cryptography` и `pyjwt`, а не
пишутся заново. Правильность сверяется с контрольным примером из
приложения A RFC 8291 — байт в байт.

Сообщение шифруется для одного устройства: ключ получателя (`p256dh`) и
общий секрет (`auth`) браузер выдаёт при подписке, и служба доставки —
Google, Mozilla, Apple — видит только шифротекст. Текст уведомления не
читает никто, кроме браузера, которому он адресован.
"""

import hmac
import os
import struct
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode
from dataclasses import dataclass
from hashlib import sha256
from typing import Final
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

# Размер записи в заголовке aes128gcm. Сообщение всегда одна запись: предел
# полезной нагрузки у служб доставки — 4 КБ, а запись вмещает 4 КБ.
RECORD_SIZE: Final = 4096
# Сколько живёт подпись VAPID. RFC разрешает до суток; двенадцать часов —
# запас на рассинхрон часов у службы доставки без лишнего срока годности.
VAPID_TTL_SECONDS: Final = 12 * 60 * 60

_KEY_INFO: Final = b"WebPush: info\x00"
_CEK_INFO: Final = b"Content-Encoding: aes128gcm\x00"
_NONCE_INFO: Final = b"Content-Encoding: nonce\x00"
# Разделитель последней записи: RFC 8188 требует его в конце открытого текста.
_LAST_RECORD: Final = b"\x02"
_P256_POINT_BYTES: Final = 65
_AUTH_BYTES: Final = 16


class PushKeyError(ValueError):
    """Ключ устройства или отправителя не годится для шифрования."""


def b64url_decode(value: str) -> bytes:
    """base64url без выравнивания — так ключи отдаёт браузер."""
    return urlsafe_b64decode(value + "=" * (-len(value) % 4))


def b64url_encode(raw: bytes) -> str:
    """base64url без выравнивания."""
    return urlsafe_b64encode(raw).rstrip(b"=").decode()


def hkdf(salt: bytes, ikm: bytes, info: bytes, length: int) -> bytes:
    """HKDF-SHA256 на одну итерацию расширения: длины здесь не больше 32."""
    prk = hmac.new(salt, ikm, sha256).digest()
    return hmac.new(prk, info + b"\x01", sha256).digest()[:length]


def _point(raw: bytes) -> ec.EllipticCurvePublicKey:
    """Открытый ключ P-256 из несжатой точки — или внятный отказ."""
    if len(raw) != _P256_POINT_BYTES or raw[0] != 0x04:  # noqa: PLR2004 — маркер несжатой точки
        message = "Ключ устройства — не несжатая точка P-256"
        raise PushKeyError(message)
    try:
        return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
    except ValueError as exc:
        message = "Ключ устройства не лежит на кривой P-256"
        raise PushKeyError(message) from exc


def validate_device_keys(p256dh: str, auth: str) -> None:
    """Проверяет ключи подписки до того, как они попадут в базу.

    Испорченный ключ иначе всплыл бы только при первой отправке — в воркере,
    спустя часы, и без читателя, которому можно сказать, что не так.
    """
    try:
        point, secret = b64url_decode(p256dh), b64url_decode(auth)
    except ValueError as exc:
        message = "Ключи подписки — не base64url"
        raise PushKeyError(message) from exc
    _point(point)
    if len(secret) != _AUTH_BYTES:
        message = "Секрет подписки должен быть 16 байт"
        raise PushKeyError(message)


def encrypt(
    plaintext: bytes,
    p256dh: str,
    auth: str,
    *,
    sender: ec.EllipticCurvePrivateKey | None = None,
    salt: bytes | None = None,
) -> bytes:
    """Тело запроса aes128gcm для одного устройства.

    `sender` и `salt` передаются только контрольным примером RFC: в работе
    каждое сообщение получает свежую одноразовую пару ключей и свою соль, и
    повторить их значит раскрыть ключ шифрования.
    """
    receiver = _point(b64url_decode(p256dh))
    secret = b64url_decode(auth)
    ephemeral = sender or ec.generate_private_key(ec.SECP256R1())
    salt = salt or os.urandom(16)

    ua_public = receiver.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    as_public = ephemeral.public_key().public_bytes(
        Encoding.X962,
        PublicFormat.UncompressedPoint,
    )
    shared = ephemeral.exchange(ec.ECDH(), receiver)
    ikm = hkdf(secret, shared, _KEY_INFO + ua_public + as_public, 32)
    cek = hkdf(salt, ikm, _CEK_INFO, 16)
    nonce = hkdf(salt, ikm, _NONCE_INFO, 12)

    sealed = AESGCM(cek).encrypt(nonce, plaintext + _LAST_RECORD, None)
    header = salt + struct.pack("!IB", RECORD_SIZE, len(as_public)) + as_public
    return header + sealed


@dataclass(frozen=True, slots=True)
class VapidKeys:
    """Пара ключей отправителя: открытый — для браузера, закрытый — для подписи."""

    private: ec.EllipticCurvePrivateKey
    public: str

    @classmethod
    def from_private(cls, private_b64: str) -> "VapidKeys":
        """Пара из закрытого ключа в формате base64url (сырые 32 байта)."""
        try:
            scalar = int.from_bytes(b64url_decode(private_b64), "big")
            private = ec.derive_private_key(scalar, ec.SECP256R1())
        except ValueError as exc:
            message = "Закрытый ключ VAPID испорчен"
            raise PushKeyError(message) from exc
        public = private.public_key().public_bytes(
            Encoding.X962,
            PublicFormat.UncompressedPoint,
        )
        return cls(private=private, public=b64url_encode(public))

    @classmethod
    def generate(cls) -> tuple["VapidKeys", str]:
        """Новая пара и закрытый ключ строкой для `.env`."""
        private = ec.generate_private_key(ec.SECP256R1())
        raw = private.private_numbers().private_value.to_bytes(32, "big")
        return cls.from_private(b64url_encode(raw)), b64url_encode(raw)

    def authorization(self, endpoint: str, subject: str, *, now: float | None = None) -> str:
        """Заголовок `Authorization` для отправки на адрес подписки.

        Аудитория подписи — происхождение адреса (схема и хост): служба
        доставки сверяет её со своим именем, и подпись для одной службы не
        годится для другой.
        """
        parts = urlsplit(endpoint)
        issued = int(now if now is not None else time.time())
        token = jwt.encode(
            {
                "aud": f"{parts.scheme}://{parts.netloc}",
                "exp": issued + VAPID_TTL_SECONDS,
                "sub": subject,
            },
            self.private,
            algorithm="ES256",
        )
        return f"vapid t={token}, k={self.public}"
