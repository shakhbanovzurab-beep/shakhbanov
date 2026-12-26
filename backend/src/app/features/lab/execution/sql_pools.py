"""Пулы соединений исполнителя учебного SQL.

Пул на каждую учебную базу и маленький пул на личную копию читателя; таймауты
блокировок и простоя ставятся каждому соединению самим приложением, а не
доверяются настройкам кластера. Миксин собирается в `PostgresLabRunner`.
"""

import asyncio
from collections import OrderedDict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

import asyncpg

from app.features.lab.execution.base import (
    TIMEOUTS,
)
from app.features.lab.limits import (
    WORKSPACE_POOLS,
)
from app.features.lab.schemas import ExecuteRequest
from app.features.lab.workspaces import Workspaces

# Соединений на одну учебную базу. Запрос читателя живёт секунды, а баз
# несколько: держать под каждую большой пул незачем.
POOL_MAX_SIZE: Final = 5
# Соединений к одной личной копии. Копия принадлежит одному читателю, и
# больше одного запроса разом он не шлёт: ячейки идут по очереди.
PERSONAL_POOL_SIZE: Final = 1

# Таймаут удержания блокировки и простоя в транзакции. Дублируют умолчания
# роли: приложение не должно полагаться на то, что кластер настроен верно.
LOCK_TIMEOUT_MS: Final = 2000
IDLE_IN_TRANSACTION_MS: Final = 15_000


class PostgresPools:
    """Пулы учебных баз и личных копий: создание по первому обращению и закрытие."""

    _dsn: str
    _author_dsn: str | None
    _workspaces: Workspaces | None
    _pools: dict[str, asyncpg.Pool]
    _personal: OrderedDict[str, asyncpg.Pool]
    _lock: asyncio.Lock

    async def _personal_name(self, dataset_id: str, owner: str) -> str | None:
        """Имя личной копии, если она заведена."""
        if self._workspaces is None:
            return None
        return await self._workspaces.find(dataset_id, owner)

    async def _personal_pool(self, database: str) -> asyncpg.Pool:
        """Пул к личной копии. Их немного, и лишние закрываются по очереди."""
        existing = self._personal.get(database)
        if existing is not None:
            self._personal.move_to_end(database)
            return existing
        async with self._lock:
            existing = self._personal.get(database)
            if existing is not None:
                return existing
            if self._author_dsn is None:  # pragma: no cover — проверено вызывающим
                message = "роль записи не настроена"
                raise RuntimeError(message)
            created = await asyncpg.create_pool(
                self._author_dsn,
                database=database,
                min_size=0,
                max_size=PERSONAL_POOL_SIZE,
                server_settings={"application_name": f"lab:{database}"},
            )
            if created is None:  # pragma: no cover — асинхронный контракт asyncpg
                message = f"не удалось открыть пул к копии «{database}»"
                raise RuntimeError(message)
            self._personal[database] = created
            while len(self._personal) > WORKSPACE_POOLS:
                _, stale = self._personal.popitem(last=False)
                await stale.close()
            return created

    @asynccontextmanager
    async def acquire(self, dataset_id: str) -> AsyncIterator[asyncpg.Connection]:
        """Соединение с базой набора из общего пула.

        Обзор схемы ходит тем же пулом, что и запуск: второй набор соединений
        к той же базе ради чтения каталога — лишний расход и лишняя настройка.
        """
        pool = await self._pool(dataset_id)
        async with pool.acquire() as connection:
            yield connection

    async def close(self) -> None:
        """Закрывает пулы при остановке приложения."""
        async with self._lock:
            for pool in (*self._pools.values(), *self._personal.values()):
                await pool.close()
            self._pools.clear()
            self._personal.clear()

    async def _pool(self, dataset_id: str) -> asyncpg.Pool:
        """Пул соединений к базе набора; создаётся при первом обращении."""
        existing = self._pools.get(dataset_id)
        if existing is not None:
            return existing
        async with self._lock:
            # Пока ждали замок, пул мог создать соседний запрос.
            existing = self._pools.get(dataset_id)
            if existing is not None:
                return existing
            created = await asyncpg.create_pool(
                self._dsn,
                database=dataset_id,
                min_size=0,
                max_size=POOL_MAX_SIZE,
                server_settings={"application_name": f"lab:{dataset_id}"},
            )
            if created is None:  # pragma: no cover — асинхронный контракт asyncpg
                message = f"не удалось открыть пул к набору «{dataset_id}»"
                raise RuntimeError(message)
            self._pools[dataset_id] = created
            return created

    @staticmethod
    async def _apply_timeouts(
        connection: asyncpg.Connection,
        request: ExecuteRequest,
    ) -> None:
        """Ставит потолки на время внутри транзакции.

        `SET LOCAL` действует до конца транзакции и не переживает возврат
        соединения в пул: настройка одного читателя не должна доставаться
        следующему.
        """
        budget = request.timeout_ms or TIMEOUTS["sql"] * 1000
        await connection.execute(f"SET LOCAL statement_timeout = {int(budget)}")
        await connection.execute(f"SET LOCAL lock_timeout = {LOCK_TIMEOUT_MS}")
        await connection.execute(
            f"SET LOCAL idle_in_transaction_session_timeout = {IDLE_IN_TRANSACTION_MS}",
        )
