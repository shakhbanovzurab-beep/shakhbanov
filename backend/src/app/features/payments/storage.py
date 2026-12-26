"""Файлы цифровых материалов в закрытой корзине S3.

Корзина отдельная от публичной (`S3_BUCKET` смотрит в CDN): у файла товара
нет публичного адреса, и знание ключа ничего не даёт без подписи. Ссылка на
скачивание — подписанная (presigned) и живёт минуты; её выписывает сервер
только после проверки права (`downloads.py`).

Клиент — `private_s3.bucket_client`: со своими ключами корзины, если они
заданы, иначе общий с медиа.
"""

import hashlib
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Final
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import UploadFile

from app.core.errors import ConflictError, PayloadTooLargeError
from app.core.logging import get_logger
from app.features.payments.config import payment_settings
from app.features.payments.private_s3 import bucket_client

log = get_logger(__name__)

_CHUNK: Final = 1024 * 1024
_NAME_LIMIT: Final = 255
_MEGABYTE: Final = 1024 * 1024


@dataclass(frozen=True, slots=True)
class StoredFile:
    """Что известно о загруженном файле."""

    key: str
    name: str
    size: int
    content_type: str
    sha256: str


def _bucket() -> str:
    bucket = payment_settings.s3_private_bucket
    if not bucket:
        raise ConflictError("Закрытая корзина не настроена", code="storage_not_configured")
    return bucket


def safe_name(raw: str | None) -> str:
    """Имя файла для покупателя: без пути, управляющих символов и кавычек."""
    name = PurePosixPath((raw or "").replace("\\", "/")).name
    cleaned = "".join(ch for ch in name if ch.isprintable() and ch not in '"<>|:*?')
    return cleaned.strip()[:_NAME_LIMIT] or "download.bin"


async def _measure(upload: UploadFile, limit: int) -> tuple[int, str]:
    """Размер и SHA-256 файла; обрывается на превышении предела."""
    digest = hashlib.sha256()
    size = 0
    while chunk := await upload.read(_CHUNK):
        size += len(chunk)
        if size > limit:
            raise PayloadTooLargeError(f"Файл больше {limit // _MEGABYTE} МБ")
        digest.update(chunk)
    await upload.seek(0)
    return size, digest.hexdigest()


async def store_product_file(product_id: UUID, upload: UploadFile) -> StoredFile:
    """Кладёт файл товара в закрытую корзину под новым ключом.

    Ключ новый на каждую загрузку: замена файла не трогает объект, на который
    могла быть выписана живая ссылка, — старый удаляется после записи нового.
    """
    bucket = _bucket()
    limit = payment_settings.product_file_max_mb * _MEGABYTE
    size, sha256 = await _measure(upload, limit)
    if size == 0:
        raise ConflictError("Файл пуст", code="empty_file")
    name = safe_name(upload.filename)
    suffix = PurePosixPath(name).suffix.lower()[:16]
    key = f"products/{product_id}/{uuid4().hex}{suffix}"
    content_type = upload.content_type or "application/octet-stream"
    client = await bucket_client()
    await client.upload_fileobj(
        upload.file,
        bucket,
        key,
        ExtraArgs={"ContentType": content_type, "CacheControl": "private, no-store"},
    )
    log.info("product_file_stored", product_id=str(product_id), size=size)
    return StoredFile(key=key, name=name, size=size, content_type=content_type, sha256=sha256)


async def delete_file(key: str) -> None:
    """Удаляет прежний файл товара; отсутствие объекта — не ошибка."""
    client = await bucket_client()
    await client.delete_object(Bucket=_bucket(), Key=key)


async def presigned_url(key: str, filename: str) -> str:
    """Ссылка на скачивание, живущая `DOWNLOAD_PRESIGN_SECONDS`.

    Имя файла приходит в `Content-Disposition: attachment`: браузер
    сохраняет файл, а не открывает его на домене хранилища.
    """
    client = await bucket_client()
    disposition = f"attachment; filename*=UTF-8''{quote(filename)}"
    url: str = await client.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": _bucket(),
            "Key": key,
            "ResponseContentDisposition": disposition,
            "ResponseContentType": "application/octet-stream",
        },
        ExpiresIn=payment_settings.download_presign_seconds,
    )
    return url
