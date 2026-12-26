"""Клиент закрытой корзины файлов товаров.

У закрытой корзины могут быть свои ключи доступа — отдельные от публичной
корзины медиа. Так и надёжнее: ключ, утёкший из загрузки аватаров, не
открывает купленные материалы. Если свои ключи не заданы, используется
общий клиент медиа с его ключами.
"""

from contextlib import AbstractAsyncContextManager
from typing import Any

import aioboto3

from app.features.media.service import storage_client
from app.features.payments.config import payment_settings


class _Holder:
    """Один клиент на процесс: описание сервиса и TLS не собираются заново."""

    session = aioboto3.Session()
    manager: AbstractAsyncContextManager[Any] | None = None
    client: Any = None


def _own_keys() -> tuple[str, str] | None:
    access = payment_settings.s3_private_access_key
    secret = payment_settings.s3_private_secret_key
    if access is None or secret is None:
        return None
    return access.get_secret_value(), secret.get_secret_value()


async def bucket_client() -> Any:
    """Клиент для закрытой корзины: со своими ключами или общий."""
    keys = _own_keys()
    if keys is None:
        return await storage_client()
    if _Holder.client is None:
        _Holder.manager = _Holder.session.client(
            "s3",
            endpoint_url=payment_settings.s3_private_endpoint_url,
            region_name=payment_settings.s3_private_region,
            aws_access_key_id=keys[0],
            aws_secret_access_key=keys[1],
        )
        _Holder.client = await _Holder.manager.__aenter__()
    return _Holder.client


async def close_bucket_client() -> None:
    """Закрывает свой клиент при остановке процесса."""
    if _Holder.manager is not None:
        await _Holder.manager.__aexit__(None, None, None)
    _Holder.manager = None
    _Holder.client = None
