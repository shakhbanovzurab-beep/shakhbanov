"""Наблюдаемость фоновых задач.

Планировщик задач не был развёрнут вовсе: две задачи по расписанию —
переиндексация семантического слоя и обучение рекомендателя — не выполнялись
ни разу, и об этом не говорило ничего. `post_chunks` и `model_versions`
оставались пустыми, Qdrant — без коллекций, а `/health` отвечал двухсоткой.

Отсюда две вещи. Отметка последнего успеха: задача, переставшая выполняться,
видна по возрасту этой отметки, а не по тому, что кто-то однажды заглянул в
таблицу. И общий обёртыватель, который эту отметку ставит, — чтобы новая
задача получала наблюдаемость по факту существования, а не по внимательности
автора.
"""

import time
from collections.abc import Callable, Coroutine
from functools import wraps
from typing import Any, Final, ParamSpec, TypeVar

from app.core import cache
from app.core.logging import get_logger
from app.core.metrics import job_last_success_timestamp, observe_job

log = get_logger(__name__)

# Отметки живут в Redis, а не в памяти процесса: воркер и API — разные
# процессы, и отвечать на вопрос «когда задача выполнялась» должен тот, у кого
# спрашивают, а не тот, кто выполнял.
_PREFIX: Final = "job:last-success:"
# Отметка переживает любой разумный интервал расписания.
_TTL_SECONDS: Final = 60 * 60 * 24 * 30

P = ParamSpec("P")
R = TypeVar("R")


async def mark_success(job: str, at: float) -> None:
    """Запоминает время успешного выполнения задачи."""
    job_last_success_timestamp.labels(job=job).set(at)
    try:
        await cache.client().set(f"{_PREFIX}{job}", str(at), ex=_TTL_SECONDS)
    except Exception as exc:  # noqa: BLE001 — кэш не должен ронять задачу
        log.warning("job_mark_failed", job=job, error=type(exc).__name__)


async def last_success(job: str) -> float | None:
    """Когда задача последний раз выполнилась успешно."""
    try:
        raw = await cache.client().get(f"{_PREFIX}{job}")
    except Exception as exc:  # noqa: BLE001 — кэш не должен ронять проверку
        log.warning("job_read_failed", job=job, error=type(exc).__name__)
        return None
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def tracked(job: str) -> Callable[
    [Callable[P, Coroutine[Any, Any, R]]],
    Callable[P, Coroutine[Any, Any, R]],
]:
    """Оборачивает задачу отметкой успеха, метрикой и записью в журнал."""

    def decorator(
        func: Callable[P, Coroutine[Any, Any, R]],
    ) -> Callable[P, Coroutine[Any, Any, R]]:
        @wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            started = time.perf_counter()
            try:
                result = await func(*args, **kwargs)
            except Exception:
                observe_job(job, ok=False, finished_at=time.time())
                log.exception("job_failed", job=job)
                raise
            finished = time.time()
            observe_job(job, ok=True, finished_at=finished)
            await mark_success(job, finished)
            log.info("job_done", job=job, duration_ms=round((time.perf_counter() - started) * 1000))
            return result

        return wrapper

    return decorator


__all__ = ["last_success", "mark_success", "tracked"]
