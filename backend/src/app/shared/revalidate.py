"""Сброс кэша фронтенда по сигналу бэкенда.

Next.js держит ответы API минутами, и без этого вызова правка доезжает до
читателя с опозданием: свежая статья появляется в ленте через минуту,
добавленный проект — через пять. Ручка на стороне фронтенда принимает теги
и адреса и сбрасывает ровно их.

Вызов не вправе уронить операцию, которая его затеяла: погашенный фронтенд —
не причина отказать редактору в сохранении. Худшее, что здесь случается, —
строка в журнале.
"""

import httpx

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)


async def revalidate_frontend(
    tags: tuple[str, ...] | list[str],
    paths: tuple[str, ...] | list[str],
    *,
    reason: str,
) -> None:
    """Просит фронтенд забыть перечисленные теги и адреса.

    `reason` попадает только в журнал: по нему видно, чья правка сбрасывала
    кэш, когда сброс не удался.
    """
    url = settings.frontend_revalidate_url
    token = settings.frontend_revalidate_token
    # Настройки нет — стенд поднят без фронтенда (тесты, локальный API).
    # Это не ошибка: сбрасывать нечего.
    if not url or token is None:
        return

    payload = {"tags": list(tags), "paths": list(paths)}
    try:
        async with httpx.AsyncClient(
            timeout=settings.frontend_revalidate_timeout_seconds,
        ) as client:
            response = await client.post(
                url,
                json=payload,
                headers={"X-Revalidate-Token": token.get_secret_value()},
            )
            response.raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("revalidate_failed", reason=reason, error=str(exc))


__all__ = ["revalidate_frontend"]
