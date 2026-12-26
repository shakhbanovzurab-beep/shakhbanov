"""Сторож шагов машины: падение подряд — сообщение человеку.

Ночь на 13 октября: база кончилась по подключениям, и шаги машины падали
часами — оценка, письмо, выпуск. Prometheus с правилом «фоновые задачи
падают» на сервере не поднят, ежедневный отчёт приходит раз в сутки, и
автономная машина стояла молча. Сторож живёт в самой машине и не зависит ни
от чего, кроме Redis и Telegram.

Одиночный сбой — не повод будить человека: чужой сайт ответил не вовремя,
провайдер моделей моргнул. Поводом служит серия: третье падение подряд,
дальше напоминание раз в три часа и отбой, когда шаг заработал.
"""

from typing import Final

from app.core import cache
from app.core.logging import get_logger
from app.core.telegram import deliver

log = get_logger(__name__)

_PREFIX: Final = "news:failures:"

#: Сколько падений подряд — уже серия. Шаг идёт раз в пять минут, так что
#: третье падение — это четверть часа без работы.
STREAK: Final = 3

#: Как часто напоминать о продолжающейся серии: раз в 36 прогонов, то есть
#: раз в три часа при цепочке раз в пять минут.
REMIND_EVERY: Final = 36

#: Сколько помнить серию без новых падений. Сутки: шаг, молчавший дольше,
#: начинает счёт заново.
TTL: Final = 24 * 3600


async def failed(step: str, exc: BaseException) -> None:
    """Отмечает падение шага; на серии зовёт человека."""
    try:
        client = cache.client()
        streak = int(await client.incr(f"{_PREFIX}{step}"))
        await client.expire(f"{_PREFIX}{step}", TTL)
    except Exception as error:  # noqa: BLE001 — сторож не роняет шаг второй раз
        log.warning("news_alarm_unavailable", step=step, error=type(error).__name__)
        return
    if streak == STREAK or (streak > STREAK and (streak - STREAK) % REMIND_EVERY == 0):
        await deliver(
            f"Новостная машина: шаг {step} падает {streak} раз подряд — "
            f"{type(exc).__name__}: {str(exc)[:200]}",
        )


async def recovered(step: str) -> None:
    """Сбрасывает серию; если она была, говорит, что шаг заработал."""
    try:
        client = cache.client()
        streak = int(await client.getdel(f"{_PREFIX}{step}") or 0)
    except Exception as error:  # noqa: BLE001 — сторож не роняет шаг второй раз
        log.warning("news_alarm_unavailable", step=step, error=type(error).__name__)
        return
    if streak >= STREAK:
        await deliver(f"Новостная машина: шаг {step} снова работает после {streak} падений.")
