#!/usr/bin/env python3
"""Выгрузка резервной копии в объектное хранилище.

Копия на том же диске, что и база, — это не резервная копия. Хранилище берётся
то же, что и для медиа, но **другими** ключами: у медийного ключа есть право
удаления, и компрометация приложения не должна означать потерю копий.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import boto3


def _client() -> object:
    """Клиент хранилища на отдельных ключах резервного копирования."""
    return boto3.client(
        "s3",
        endpoint_url=os.environ["BACKUP_S3_ENDPOINT_URL"],
        region_name=os.environ.get("BACKUP_S3_REGION", "ru-1"),
        aws_access_key_id=os.environ["BACKUP_S3_ACCESS_KEY"],
        aws_secret_access_key=os.environ["BACKUP_S3_SECRET_KEY"],
    )


def main(paths: list[str]) -> int:
    """Выгружает переданные файлы под префиксом даты."""
    bucket = os.environ["BACKUP_S3_BUCKET"]
    prefix = os.environ.get("BACKUP_S3_PREFIX", "postgres")
    client = _client()
    for raw in paths:
        path = Path(raw)
        key = f"{prefix}/{path.name}"
        client.upload_file(str(path), bucket, key)  # type: ignore[attr-defined]
        print(f"→ s3://{bucket}/{key}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
