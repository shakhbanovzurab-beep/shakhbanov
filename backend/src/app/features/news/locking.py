"""Замок на прогон: две копии одной задачи не должны идти разом.

Задачи расписаны по часам, но длительность прогона не гарантирована ничем:
чтение сотни страниц с паузами занимает минуты, письмо — тоже, а при медленном
провайдере и дольше. Прогон, не успевший закончиться к следующему сроку,
встретится с собственной второй копией.

Для опроса лент это стоило бы лишнего трафика. Для выпуска — второй статьи об
одном событии: уникальность по событию спасёт от второй строки в базе, но два
процесса, одновременно прошедшие проверку «публикации ещё нет», успеют сделать
два коммита в git.

Замок живёт в Redis, а не в памяти процесса: воркеров может быть несколько, и
то, что знает один, для остальных не существует. Срок у замка обязателен —
процесс, убитый посреди прогона, иначе заблокировал бы задачу навсегда.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from app.core import cache
from app.core.logging import get_logger

log = get_logger(__name__)

#: Префикс ключей. Отдельный от кэша: замок — не кэш, и сбрасывать его вместе
#: с кэшем нельзя.
_PREFIX: Final = "news:lock:"

#: Сколько живёт замок, если его не сняли. Больше самого долгого прогона и
#: меньше промежутка между запусками: первое, чтобы не отпереть работающего,
#: второе — чтобы убитый процесс не держал задачу до утра.
DEFAULT_TTL: Final = 25 * 60


@asynccontextmanager
async def only_one(name: str, ttl: int = DEFAULT_TTL) -> AsyncIterator[bool]:
    """Отдаёт `True` тому, кто занял замок, и `False` остальным.

    Не исключение и не ожидание: задача, не получившая замок, ничего не
    делает и завершается успешно. Ждать нечего — работу делает тот, кто уже
    внутри, а копиться в очереди значило бы повторить то же самое позже.
    """
    key = f"{_PREFIX}{name}"
    client = cache.client()
    try:
        taken = bool(await client.set(key, "1", ex=ttl, nx=True))
    except Exception as exc:  # noqa: BLE001 — недоступный Redis не повод падать
        # Замок недоступен. Пропускаем прогон: работать без защиты хуже, чем
        # пропустить час, — вторая публикация дороже пропущенной.
        log.warning("news_lock_unavailable", name=name, error=type(exc).__name__)
        yield False
        return

    if not taken:
        log.info("news_lock_busy", name=name)
        yield False
        return

    try:
        yield True
    finally:
        try:
            await client.delete(key)
        except Exception as exc:  # noqa: BLE001 — срок снимет замок сам
            log.warning("news_unlock_failed", name=name, error=type(exc).__name__)
