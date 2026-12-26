"""Учёт учебной среды: допуск запуска и списание потраченного.

Бюджет процессорного времени, одновременность, владение сессией, объём
пакетов — всё, что сервис проверяет до запуска и списывает после. Сам сервис
(`service.py`) только зовёт эти шаги вокруг исполнения.
"""

import asyncio
import contextlib
import time
from collections.abc import Mapping

from app.core.errors import PermissionDeniedError, RateLimitedError
from app.features.lab import metrics
from app.features.lab.broker.magic import install_request
from app.features.lab.execution.base import LabRunner
from app.features.lab.execution.python import BrokerRunner
from app.features.lab.identity import Identity
from app.features.lab.limits import SANDBOX_CPUS, SPARK_CPUS
from app.features.lab.schemas import CommRequest, ExecuteRequest, LabLanguage
from app.features.lab.sessions import SessionRegistry


class LabQuotas:
    """Допуск и списание: квоты читателя вокруг каждого запуска и сообщения виджета."""

    _runners: Mapping[LabLanguage, LabRunner]
    _sessions: SessionRegistry | None
    _chores: set[asyncio.Task[None]]
    _installed: dict[str, int]

    async def _admit_comm(self, request: CommRequest, who: Identity) -> str | None:
        """Пускает сообщение виджета: бюджет, одновременность, владение."""
        if self._sessions is None:
            return None
        try:
            await self._sessions.ensure_cpu_budget(who.keys)
            ticket = await self._sessions.begin_run(who.owner)
        except RateLimitedError as refusal:
            metrics.observe_refusal(refusal.code)
            raise
        try:
            await self._sessions.claim(request.session_id, who.owner)
        except (RateLimitedError, PermissionDeniedError) as refusal:
            metrics.observe_refusal(refusal.code)
            await self._sessions.end_run(who.owner, ticket)
            raise
        return ticket

    async def _settle_comm(
        self,
        who: Identity,
        ticket: str | None,
        started: float,
        language: LabLanguage,
    ) -> None:
        """Списывает потраченное обработчиком виджета.

        Уборка переживает отмену тем же способом, что и у ячейки: читатель
        уходит со страницы посреди движения ползунка, запрос отменяется, а
        отметка о запуске обязана сняться — иначе следующая ячейка получит
        отказ из-за виджета.
        """
        if self._sessions is None or ticket is None:
            return
        chore = asyncio.ensure_future(self._charge_comm(who, ticket, started, language))
        self._chores.add(chore)
        chore.add_done_callback(self._chores.discard)
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.shield(chore)

    async def _charge_comm(
        self,
        who: Identity,
        ticket: str,
        started: float,
        language: LabLanguage,
    ) -> None:
        """Снимает отметку о сообщении виджета и списывает потраченное."""
        if self._sessions is None:
            return
        await self._sessions.end_run(who.owner, ticket)
        share = SPARK_CPUS if language == "pyspark" else SANDBOX_CPUS
        spent = (time.perf_counter() - started) * share
        await self._sessions.charge_cpu(who.keys, spent)
        metrics.observe_cpu(spent)

    async def _admit(self, request: ExecuteRequest, who: Identity) -> str | None:
        """Пускает запуск или отказывает и возвращает отметку о нём.

        Порядок проверок — от дешёвых к дорогим и от общих к частным: сперва
        исчерпанный бюджет, потом одновременность, потом владение сессией.
        Обратный порядок означал бы, что читатель с исчерпанной квотой всё
        равно занимает место в реестре сессий.
        """
        if self._sessions is None:
            return None
        try:
            await self._sessions.ensure_cpu_budget(who.keys)
            if install_request(request.code) is not None:
                await self._sessions.ensure_install_budget(who.keys)
            ticket = await self._sessions.begin_run(who.owner)
        except RateLimitedError as refusal:
            metrics.observe_refusal(refusal.code)
            raise
        try:
            if request.session_id:
                # Квота считает то, что занимает память: контейнер. SQL идёт в
                # общий учебный PostgreSQL и своей песочницы не заводит, а
                # занятое им место в квоте отнимало у читателя ячейку
                # ноутбука — при том, что стенду оно ничего не стоило.
                if isinstance(self._runners.get(request.language), BrokerRunner):
                    await self._sessions.ensure_capacity(who.owner, request.session_id)
                await self._sessions.claim(request.session_id, who.owner)
        except (RateLimitedError, PermissionDeniedError) as refusal:
            metrics.observe_refusal(refusal.code)
            await self._sessions.end_run(who.owner, ticket)
            raise
        return ticket

    async def _settle(
        self,
        who: Identity,
        ticket: str | None,
        started: float,
        request: ExecuteRequest,
        waited: float = 0.0,
    ) -> None:
        """Списывает потраченное и снимает отметку о запуске.

        Уборка переживает отмену запроса. «Остановить» — это обрыв соединения,
        и вместе с ним отменяется задача, считавшая запрос; первое же
        ожидание внутри `finally` кидало отмену дальше, и отметка о запуске
        оставалась в Redis до истечения срока. Читатель останавливал ячейку и
        на пять минут получал «предыдущая ячейка ещё считается» — на ячейку,
        которой уже не было.

        Поэтому уборка идёт отдельной задачей: отмена вызывающего её не
        трогает. Ждём её здесь же и до конца — иначе следующая ячейка успела
        бы прийти раньше, чем снялась отметка, и получила бы отказ на ровном
        месте.
        """
        if self._sessions is None or ticket is None:
            return
        chore = asyncio.ensure_future(self._charge(who, ticket, started, request, waited))
        # Ссылка на задачу нужна, пока та живёт: сборщик мусора вправе
        # выбросить задачу, на которую никто не смотрит, вместе с уборкой.
        self._chores.add(chore)
        chore.add_done_callback(self._chores.discard)
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.shield(chore)

    async def _charge(
        self,
        who: Identity,
        ticket: str,
        started: float,
        request: ExecuteRequest,
        waited: float = 0.0,
    ) -> None:
        """Снимает отметку о запуске и списывает потраченное.

        Отметка снимается первой: она держит читателя, а списание — только
        счётчик. Сбой на списании не должен оставлять человека без кнопки
        «Выполнить».
        """
        if self._sessions is None:
            return
        await self._sessions.end_run(who.owner, ticket)
        # Списывается процессорное время, а не время ожидания: песочница
        # PySpark получает целое ядро, обычная — половину, и час у них стоит
        # по-разному.
        share = SPARK_CPUS if request.language == "pyspark" else SANDBOX_CPUS
        spent = max(time.perf_counter() - started - waited, 0.0) * share
        await self._sessions.charge_cpu(who.keys, spent)
        metrics.observe_cpu(spent)
        await self._charge_packages(who, request)

    async def _charge_packages(self, who: Identity, request: ExecuteRequest) -> None:
        """Списывает объём установленных пакетов.

        Размер известен только после установки — заранее его не знает и сам
        pip. Поэтому бюджет проверяется до, а списывается после: по
        фактическому размеру тома, который брокер читает с файловой системы, а
        не со слов песочницы.
        """
        runner = self._runners.get(request.language)
        if (
            self._sessions is None
            or request.session_id is None
            or not isinstance(runner, BrokerRunner)
            or install_request(request.code) is None
        ):
            return
        # Пакеты живут в песочнице, а она одна на читателя и язык: считать их
        # по сессии значило бы списывать один и тот же том столько раз,
        # сколько блоков открыто на странице.
        key = f"{who.owner}:{request.language}"
        size = await runner.packages_bytes(who.owner, request.language)
        grown = size - self._installed.get(key, 0)
        self._installed[key] = size
        await self._sessions.charge_install(who.keys, grown)
        metrics.observe_install(max(grown, 0))
