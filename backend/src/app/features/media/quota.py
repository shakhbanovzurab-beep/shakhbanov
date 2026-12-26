"""Суточная квота на загрузки.

Ограничение частоты отвечает на вопрос «как часто», квота — на вопрос «сколько
всего». Без второго вопроса проверенный аккаунт превращает публичный CDN в
бесплатный хостинг: двадцать файлов в минуту при круглосуточной работе — это
десятки гигабайт в сутки, за которые платит владелец сайта.

Счётчик живёт в Redis и сбрасывается вместе с сутками. Точность здесь не нужна:
это защита от злоупотребления, а не биллинг.
"""

from datetime import UTC, datetime
from typing import Final
from uuid import UUID

from redis.asyncio import Redis

from app.core.config import settings
from app.core.errors import RateLimitedError
from app.core.logging import get_logger

log = get_logger(__name__)

_PREFIX: Final = "upload-quota:"
_SECONDS_IN_DAY: Final = 60 * 60 * 24


def _key(user_id: UUID) -> str:
    """Ключ суток: меняется в полночь UTC вместе с окном квоты."""
    day = datetime.now(UTC).strftime("%Y%m%d")
    return f"{_PREFIX}{day}:{user_id}"


def _seconds_until_tomorrow() -> int:
    """Сколько секунд осталось до обнуления квоты."""
    now = datetime.now(UTC)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, _SECONDS_IN_DAY - int((now - midnight).total_seconds()))


class UploadQuota:
    """Считает загруженное за сутки: и число файлов, и объём."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def reserve(self, user_id: UUID, size: int) -> None:
        """Учитывает загрузку или отказывает, если суточный лимит исчерпан."""
        key = _key(user_id)
        try:
            pipe = self._redis.pipeline()
            pipe.hincrby(key, "files", 1)
            pipe.hincrby(key, "bytes", size)
            pipe.expire(key, _SECONDS_IN_DAY)
            files, used, _ = await pipe.execute()
        except Exception as exc:  # noqa: BLE001 — недоступный кэш не должен ронять загрузку
            log.warning("upload_quota_unavailable", error=type(exc).__name__)
            return

        if int(files) > settings.upload_daily_quota_files:
            raise RateLimitedError.after(
                _seconds_until_tomorrow(),
                f"Суточный лимит загрузок исчерпан ({settings.upload_daily_quota_files} файлов)",
                code="upload_quota_files",
            )
        if int(used) > settings.upload_daily_quota_bytes:
            megabytes = settings.upload_daily_quota_bytes // 1024 // 1024
            raise RateLimitedError.after(
                _seconds_until_tomorrow(),
                f"Суточный объём загрузок исчерпан ({megabytes} МБ)",
                code="upload_quota_bytes",
            )
