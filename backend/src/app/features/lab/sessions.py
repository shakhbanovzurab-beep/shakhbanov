"""Учёт читателей: владение сессиями и квоты потребления.

Сессию называет клиент — в ноутбуке это `notebook-:r7:`, где `:r7:` выдал
React. Идентификатор угадывается с первой попытки, поэтому владелец
закрепляется за сессией и проверяется до того, как код доедет до песочницы.

Квоты считаются по тому, что стоит денег, а не по тому, что легко посчитать.
Число запусков не ограничивает ничего: майнер укладывается в сотню запусков по
тридцать секунд. Ограничивают процессорные секунды, одновременность и объём
скачанного при установке пакетов.

Все счётчики живут в Redis, а не в памяти процесса: реплик API несколько, и
квота, известная одной из них, для остальных не существует.
"""

import time
import uuid
from collections.abc import Sequence
from typing import Final

from redis.asyncio import Redis

from app.core.errors import PermissionDeniedError, RateLimitedError
from app.core.logging import get_logger
from app.features.lab.limits import (
    CONCURRENT_RUNS_PER_OWNER,
    CPU_SECONDS_PER_HOUR,
    HARD_TTL_SECONDS,
    IDLE_TTL_SECONDS,
    INSTALL_BYTES_PER_HOUR,
    SESSIONS_PER_OWNER,
)

log = get_logger(__name__)

SESSION_PREFIX: Final = "lab:session:"
OWNED_PREFIX: Final = "lab:sessions:"
CPU_PREFIX: Final = "lab:cpu:"
INSTALL_PREFIX: Final = "lab:install:"
FLIGHT_PREFIX: Final = "lab:flight:"

SECONDS_PER_HOUR: Final = 3600
# Сколько живёт отметка о начатом запуске, если его никто не закрыл. Процесс
# API может упасть посреди ячейки, и счётчик одновременности без срока
# годности закрыл бы читателю доступ навсегда.
FLIGHT_TTL: Final = 300


class SessionRegistry:
    """Владение сессиями и потолки потребления."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    # --- Владение --------------------------------------------------------

    async def claim(self, session_id: str, owner: str) -> None:
        """Закрепляет сессию за владельцем или отказывает чужому.

        Захват атомарный: `SET NX` либо ставит владельца, либо сообщает, что
        владелец уже есть. Проверка «прочитать и записать» двумя вызовами
        отдавала бы сессию тому, кто успел вклиниться между ними.
        """
        key = f"{SESSION_PREFIX}{session_id}"
        taken = await self._redis.set(key, owner, ex=IDLE_TTL_SECONDS, nx=True)
        if taken:
            await self._remember(session_id, owner)
            return

        current = await self._redis.get(key)
        if current is not None and current != owner:
            log.info("lab_session_foreign", session=session_id)
            raise PermissionDeniedError(
                "Эта сессия принадлежит другому читателю",
                code="lab_session_foreign",
            )
        # Ключ успел истечь между попыткой и чтением — сессия ничья, берём.
        await self._redis.set(key, owner, ex=IDLE_TTL_SECONDS)
        await self._remember(session_id, owner)

    async def release(self, session_id: str) -> None:
        """Убирает сессию из реестра: песочница погашена."""
        await self._redis.delete(f"{SESSION_PREFIX}{session_id}")

    async def ensure_capacity(self, owner: str, session_id: str) -> None:
        """Проверяет, не завёл ли владелец слишком много живых сессий.

        Сессия — область видимости внутри ядра, а не контейнер: контейнер один
        на читателя и язык. Поэтому потолок здесь про память ядра, а не про
        число открытых вкладок, и обычная страница в него не упирается.
        Продолжение уже начатой сессии новой не считается.
        """
        owned = f"{OWNED_PREFIX}{owner}"
        remembered = {str(item) for item in await self._redis.smembers(owned)}
        alive = {
            session
            for session in remembered
            if await self._redis.exists(f"{SESSION_PREFIX}{session}")
        }
        if remembered - alive:
            await self._redis.srem(owned, *(remembered - alive))
        if session_id in alive or len(alive) < SESSIONS_PER_OWNER:
            return
        raise RateLimitedError.after(
            IDLE_TTL_SECONDS,
            f"Открыто больше {SESSIONS_PER_OWNER} блоков с кодом. "
            "Перезагрузите страницу — лишние ядра освободятся.",
            code="lab_too_many_sessions",
        )

    # --- Одновременность -------------------------------------------------

    async def begin_run(self, owner: str) -> str:
        """Отмечает начало запуска или отказывает: слишком много сразу.

        Отметки лежат отсортированным множеством по времени, а не счётчиком:
        счётчик, не уменьшенный из-за падения процесса, закрыл бы читателю
        доступ навсегда, а просроченные отметки отсеиваются сами.
        """
        key = f"{FLIGHT_PREFIX}{owner}"
        now = time.time()
        await self._redis.zremrangebyscore(key, 0, now - FLIGHT_TTL)
        running = await self._redis.zcard(key)
        if running >= CONCURRENT_RUNS_PER_OWNER:
            raise RateLimitedError.after(
                5,
                "Предыдущая ячейка ещё считается. Дождитесь её или остановите.",
                code="lab_run_in_flight",
            )
        ticket = uuid.uuid4().hex
        await self._redis.zadd(key, {ticket: now})
        await self._redis.expire(key, FLIGHT_TTL)
        return ticket

    async def end_run(self, owner: str, ticket: str) -> None:
        """Снимает отметку о запуске."""
        await self._redis.zrem(f"{FLIGHT_PREFIX}{owner}", ticket)

    # --- Потребление -----------------------------------------------------

    async def ensure_cpu_budget(self, keys: Sequence[str]) -> None:
        """Отказывает, когда часовой запас процессорного времени исчерпан.

        Ключей несколько намеренно. Гость опознаётся идентификатором из
        cookie, а cookie стирается одним нажатием — квота, привязанная только
        к нему, ничего не ограничивает. Поэтому у гостя вторым ключом идёт
        подсеть, и обнуляется бюджет только вместе со сменой адреса.

        Достаточно исчерпанного одного ключа: считать надо самый строгий.
        """
        for key in keys:
            used = float(await self._redis.get(self._window(CPU_PREFIX, key)) or 0)
            if used >= CPU_SECONDS_PER_HOUR:
                raise RateLimitedError.after(
                    SECONDS_PER_HOUR - int(time.time()) % SECONDS_PER_HOUR,
                    "Исчерпан часовой запас вычислений. Продолжить можно в следующем часе.",
                    code="lab_cpu_exhausted",
                )

    async def charge_cpu(self, keys: Sequence[str], seconds: float) -> None:
        """Списывает процессорные секунды со всех ключей читателя.

        Списывается верхняя оценка: время ожидания, помноженное на долю
        процессора у песочницы. Точное значение лежит в cgroup, но читать его
        на каждый запуск — лишний обход к Docker ради второго знака.
        """
        spent = max(seconds, 0.0)
        for key in keys:
            window = self._window(CPU_PREFIX, key)
            await self._redis.incrbyfloat(window, spent)
            await self._redis.expire(window, SECONDS_PER_HOUR * 2)

    async def ensure_install_budget(self, keys: Sequence[str]) -> None:
        """Отказывает, когда часовой запас на установку пакетов исчерпан."""
        for key in keys:
            used = int(await self._redis.get(self._window(INSTALL_PREFIX, key)) or 0)
            if used >= INSTALL_BYTES_PER_HOUR:
                raise RateLimitedError.after(
                    SECONDS_PER_HOUR - int(time.time()) % SECONDS_PER_HOUR,
                    "Исчерпан часовой запас на установку пакетов.",
                    code="lab_install_exhausted",
                )

    async def charge_install(self, keys: Sequence[str], size: int) -> None:
        """Списывает байты, скачанные при установке."""
        for key in keys:
            window = self._window(INSTALL_PREFIX, key)
            await self._redis.incrby(window, max(size, 0))
            await self._redis.expire(window, SECONDS_PER_HOUR * 2)

    # --- Внутреннее ------------------------------------------------------

    @staticmethod
    def _window(prefix: str, owner: str) -> str:
        """Ключ часового окна. Окно фиксированное: речь о стоимости, не о
        защите от перебора, и лишние проценты на стыке часов её не меняют."""
        return f"{prefix}{owner}:{int(time.time()) // SECONDS_PER_HOUR}"

    async def _remember(self, session_id: str, owner: str) -> None:
        """Отмечает сессию среди живых у этого владельца."""
        owned = f"{OWNED_PREFIX}{owner}"
        await self._redis.sadd(owned, session_id)
        await self._redis.expire(owned, HARD_TTL_SECONDS)
