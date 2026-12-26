"""Скачивание купленного: из кабинета и по ссылке из письма.

Два входа, одна проверка. Право — строка `Purchase` без `revoked_at`;
появиться она может только из подтверждённой оплаты (`fulfillment.py`).
Сам файл отдаёт хранилище по подписанной ссылке на минуты — сервер через
себя мегабайты не гонит, а ссылку, утёкшую в историю браузера, через пару
минут не открыть.

**Ссылка из письма** несёт номер покупки и срок, подписанные HMAC с
`SECRET_KEY` и своей приставкой назначения: подпись для скачивания нельзя
предъявить никакому другому механизму, и наоборот. Без входа в аккаунт —
письмо приходит на ту же почту, что и коды входа, то есть доверие то же.
"""

import base64
import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.config import settings
from app.core.errors import NotFoundError
from app.features.payments.config import payment_settings
from app.features.payments.shop_models import Purchase
from app.features.payments.storage import presigned_url

_PURPOSE: Final = b"payments.download.v1:"


def _sign(message: bytes) -> str:
    key = settings.secret_key.get_secret_value().encode()
    digest = hmac.new(key, _PURPOSE + message, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def sign_link(purchase_id: UUID, now: datetime | None = None) -> str:
    """Токен ссылки из письма: номер покупки, срок и подпись."""
    expires = (now or datetime.now(UTC)) + timedelta(hours=payment_settings.download_link_ttl_hours)
    message = f"{purchase_id.hex}.{int(expires.timestamp())}"
    return f"{message}.{_sign(message.encode())}"


def read_link(token: str, now: datetime | None = None) -> UUID | None:
    """Номер покупки из токена — или None, если подпись чужая или срок вышел."""
    parts = token.split(".")
    if len(parts) != 3:  # noqa: PLR2004 — номер, срок, подпись
        return None
    raw_id, raw_expires, signature = parts
    expected = _sign(f"{raw_id}.{raw_expires}".encode())
    if not hmac.compare_digest(expected.encode(), signature.encode()):
        return None
    try:
        purchase_id = UUID(hex=raw_id)
        expires = datetime.fromtimestamp(int(raw_expires), UTC)
    except ValueError:
        return None
    if expires <= (now or datetime.now(UTC)):
        return None
    return purchase_id


async def issue(session: AsyncSession, purchase_id: UUID, user_id: UUID | None) -> str:
    """Подписанная ссылка на файл, если право действует.

    `user_id` задан для входа из кабинета: чужая покупка неотличима от
    несуществующей — 404 в обоих случаях, номер покупки ничего не выдаёт.
    """
    query = (
        select(Purchase)
        .options(joinedload(Purchase.product))
        .where(Purchase.id == purchase_id, Purchase.revoked_at.is_(None))
        .with_for_update(of=Purchase)
    )
    if user_id is not None:
        query = query.where(Purchase.user_id == user_id)
    purchase: Purchase | None = await session.scalar(query)
    if purchase is None or purchase.product.file_key is None:
        raise NotFoundError("Покупка не найдена или доступ к ней закрыт")
    url = await presigned_url(purchase.product.file_key, purchase.product.file_name or "download")
    purchase.download_count += 1
    purchase.last_download_at = datetime.now(UTC)
    await session.commit()
    return url
