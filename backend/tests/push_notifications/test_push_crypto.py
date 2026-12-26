"""Звонарь: шифрование RFC 8291, подпись VAPID и проверка адреса подписки."""

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.features.notifications.push.crypto import (
    PushKeyError,
    VapidKeys,
    b64url_decode,
    b64url_encode,
    encrypt,
    validate_device_keys,
)
from app.features.notifications.push.sender import is_push_service
from tests.push_notifications.conftest import Browser

# Контрольный пример из приложения A RFC 8291.
_RFC_SENDER = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
_RFC_RECEIVER = (
    "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
)
_RFC_AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
_RFC_SALT = "DGv6ra1nlYgDCS1FRnbzlw"
_RFC_BODY = (
    "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vC"
    "YLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXL"
    "WyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
)


def test_encryption_matches_rfc_8291_byte_for_byte() -> None:
    """Своя сборка aes128gcm совпадает с контрольным примером стандарта."""
    sender = ec.derive_private_key(
        int.from_bytes(b64url_decode(_RFC_SENDER), "big"),
        ec.SECP256R1(),
    )
    body = encrypt(
        b"When I grow up, I want to be a watermelon",
        _RFC_RECEIVER,
        _RFC_AUTH,
        sender=sender,
        salt=b64url_decode(_RFC_SALT),
    )

    assert b64url_encode(body) == _RFC_BODY


def test_every_message_gets_fresh_keys_and_decrypts() -> None:
    """Два сообщения одному браузеру шифруются по-разному и оба читаются."""
    browser = Browser.new()
    auth = b64url_encode(browser.auth)
    first = encrypt(b'{"title":"a"}', browser.p256dh, auth)
    second = encrypt(b'{"title":"a"}', browser.p256dh, auth)

    assert first != second
    assert browser.decrypt(first) == {"title": "a"}
    assert browser.decrypt(second) == {"title": "a"}


def test_vapid_signature_is_verifiable_and_scoped_to_service() -> None:
    """Подпись проверяется открытым ключом, и аудитория — происхождение адреса."""
    pair, _ = VapidKeys.generate()
    header = pair.authorization(
        "https://fcm.googleapis.com/fcm/send/abc",
        "mailto:hello@shakhbanov.org",
        now=1_700_000_000,
    )
    token = header.removeprefix("vapid t=").split(",")[0]
    assert header.endswith(f"k={pair.public}")

    public = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(),
        b64url_decode(pair.public),
    )
    claims = jwt.decode(
        token,
        public,
        algorithms=["ES256"],
        audience="https://fcm.googleapis.com",
        options={"verify_exp": False},
    )
    assert claims["sub"] == "mailto:hello@shakhbanov.org"
    assert claims["exp"] - 1_700_000_000 <= 24 * 3600


def test_private_key_round_trip_restores_the_same_public_key() -> None:
    """Закрытый ключ строкой из `.env` даёт ту же пару, что выпущена."""
    pair, private = VapidKeys.generate()

    assert VapidKeys.from_private(private).public == pair.public


@pytest.mark.parametrize(
    ("p256dh", "auth"),
    [
        ("not-a-key", "BTBZMqHH6r4Tts7J_aSIgg"),
        (_RFC_RECEIVER, "c2hvcnQ"),
        (b64url_encode(b"\x04" + b"\x00" * 64), "BTBZMqHH6r4Tts7J_aSIgg"),
    ],
)
def test_broken_device_keys_are_rejected_before_storage(p256dh: str, auth: str) -> None:
    """Ключ не на кривой и короткий секрет отвергаются сразу, а не при отправке."""
    with pytest.raises(PushKeyError):
        validate_device_keys(p256dh, auth)


@pytest.mark.parametrize(
    ("endpoint", "allowed"),
    [
        ("https://fcm.googleapis.com/fcm/send/abc", True),
        ("https://updates.push.services.mozilla.com/wpush/v2/abc", True),
        ("https://web.push.apple.com/QGx", True),
        ("https://wns2-par02p.notify.windows.com/w/?token=abc", True),
        ("http://fcm.googleapis.com/fcm/send/abc", False),
        ("https://fcm.googleapis.com:8443/fcm/send/abc", False),
        ("https://user:pass@fcm.googleapis.com/fcm/send/abc", False),
        ("https://fcm.googleapis.com.evil.example/abc", False),
        ("https://evilfcm.googleapis.com.attacker.io/abc", False),
        ("https://redis:6379/", False),
        ("https://127.0.0.1/", False),
        ("https://fcm.googleapis.com:bad/", False),
        (f"https://fcm.googleapis.com/{'a' * 2000}", False),
    ],
)
def test_only_real_push_services_are_accepted(endpoint: str, *, allowed: bool) -> None:
    """Адрес подписки — только https у настоящей службы: иначе это SSRF."""
    assert is_push_service(endpoint) is allowed
