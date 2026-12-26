"""Процесс-ядро песочницы: подъём, разговор построчным JSON, остановка и прерывание.

Ядро одно на контейнер, его обслуживает `Agent`; здесь — всё, что касается
самого процесса, без знания о том, какие приказы ему отдают.
"""

import asyncio
import contextlib
import json
import os
import signal
import sys
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Final

from app.features.lab.limits import INPUT_WAIT_SECONDS
from app.features.lab.outputs import LabOutput
from app.features.lab.sandbox.environment import DEFAULT_HOME, discard, kernel_environment
from app.features.lab.sandbox.protocol import KernelGoneError, drain

WORKER: Final = Path(__file__).with_name("worker.py")


# Сколько ждать готовности ядра: подъём включает импорт numpy, pandas и
# matplotlib, и на холодном контейнере это заметная доля секунды.
START_SECONDS: Final = 60
# Сколько ждать после SIGINT, прежде чем убивать группу процессов.
GRACE_SECONDS: Final = 1.0
# Строка протокола бывает большой: таблица на пятьсот строк или картинка в
# base64 не помещаются в умолчание asyncio в 64 КБ.
LINE_LIMIT: Final = 16 * 1024 * 1024


class KernelHost:
    """Процесс-ядро сеанса и канал к нему."""

    def __init__(self) -> None:
        self._process: asyncio.subprocess.Process | None = None
        self._lock = asyncio.Lock()
        # Номер ячейки — свой у каждой сессии: в ноутбуке он рисуется как
        # `In [7]`, и общий счётчик на контейнер сбивал бы нумерацию соседних
        # блоков страницы.
        self._counts: dict[str, int] = {}
        self._home = Path(os.environ.get("SANDBOX_HOME", DEFAULT_HOME))
        # Незаконченная уборка после остановленной ячейки. Пока она идёт,
        # следующую ячейку пускать нельзя: в канале ядра ещё лежит хвост
        # прерванной.
        self._quiet: asyncio.Task[list[LabOutput]] | None = None
        # Ждёт ли ядро ответа на `input()`. Без этого признака чужой ответ
        # ушёл бы в канал заданий и был бы прочитан как следующая ячейка.
        self._awaiting = False

    @property
    def busy(self) -> bool:
        """Занято ли ядро прямо сейчас."""
        return self._lock.locked()

    @property
    def count(self) -> int:
        """Сколько ячеек посчитано этим ядром за все сессии."""
        return sum(self._counts.values())

    @property
    def alive(self) -> bool:
        """Жив ли процесс ядра."""
        return self._process is not None and self._process.returncode is None

    async def reset(self) -> None:
        """Гасит ядро: следующий запуск начнётся с чистого состояния."""
        async with self._lock:
            self._forget()

    async def close(self) -> None:
        """Гасит ядро при остановке агента."""
        self._forget()

    def _forget(self) -> None:
        """Убирает процесс ядра. Синхронно: зовётся из обработчиков отмены."""
        # Спрашивать больше некому: ядра нет, и ответ, дописанный в его канал,
        # достался бы следующему.
        self._awaiting = False
        if self._process is not None:
            discard(self._process)
            self._process = None

    async def _kernel(self) -> asyncio.subprocess.Process:
        """Процесс ядра; поднимается при первом обращении."""
        if self._process is not None and self._process.returncode is None:
            return self._process

        (self._home / "matplotlib").mkdir(parents=True, exist_ok=True)
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            str(WORKER),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            cwd=self._home,
            env=kernel_environment(),
            # Своя группа процессов: по ней гасится всё потомство разом.
            start_new_session=True,
            limit=LINE_LIMIT,
        )
        if process.stdout is None:  # pragma: no cover — канал запрошен через PIPE
            discard(process)
            message = "ядро не отдало канал вывода"
            raise RuntimeError(message)

        try:
            # Первое сообщение — «готово»: до него пределы ещё не стоят.
            await asyncio.wait_for(process.stdout.readline(), START_SECONDS)
        except BaseException:
            # Отмена приходит сюда наравне с таймаутом, и убирать за собой надо
            # одинаково: процесс уже есть, а ссылки на него ещё нет.
            discard(process)
            raise

        self._process = process
        return process

    async def _converse(
        self,
        process: asyncio.subprocess.Process,
        frame: dict[str, Any],
        timeout_ms: int,
    ) -> AsyncIterator[dict[str, Any]]:
        """Отправляет задание ядру и читает ответ до `done`.

        Заданий два вида — ячейка и сообщение виджету, — но разговор с ядром
        у них один: строка JSON туда, поток сообщений обратно.
        """
        if process.stdin is None or process.stdout is None:
            raise KernelGoneError
        process.stdin.write(json.dumps(frame, ensure_ascii=False).encode() + b"\n")
        await process.stdin.drain()

        # Ожидание ответа читателя не тратит время ячейки: пока человек
        # набирает, ядро не считает. Поэтому у ожидания свой предел, а
        # остаток отведённого ячейке возвращается, как только ответ пришёл.
        deadline = time.monotonic() + timeout_ms / 1000
        budget = 0.0
        asking = False
        while True:
            if asking:
                left = INPUT_WAIT_SECONDS
            else:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError
            line = await asyncio.wait_for(process.stdout.readline(), left)
            if not line:
                raise KernelGoneError
            message: dict[str, Any] = json.loads(line)
            if asking:
                deadline = time.monotonic() + budget
                asking = False
            if message.get("kind") == "input":
                budget = max(deadline - time.monotonic(), 0.0)
                asking = True
            yield message
            if message.get("kind") == "done":
                return

    def _stop(self, process: asyncio.subprocess.Process) -> None:
        """Останавливает счёт при обрыве соединения.

        Переменные при этом уцелевают: нажали «Остановить», а не «Рестарт».

        Остановка приходит отменой задачи, и ожидание внутри обработчика
        отменяется вместе с ней — вычитать хвост прерванной ячейки прямо здесь
        не выходит. Поэтому уборка уезжает отдельной задачей, а следующая
        ячейка дожидается её в `_settle_quiet`: иначе чужой ответ доставался
        бы ей.

        Признак ожидания ввода снимается сразу и здесь же: остановленная
        ячейка ответа уже не ждёт, а ответ, дописанный в канал заданий после
        неё, был бы прочитан как следующая ячейка.
        """
        self._awaiting = False
        self._quiet = asyncio.ensure_future(self._interrupt(process))

    async def answer(self, text: str) -> bool:
        """Отдаёт ядру ответ на `input()`.

        Замок ячейки здесь не берётся и взят быть не может: его держит та
        самая ячейка, которая ждёт ответа. Пишем прямо в канал заданий —
        другого писателя в этот момент нет.

        Отвечает `False`, когда никто не спрашивал: ответ, отправленный в
        тишину, лёг бы в канал заданий и был бы прочитан как следующая
        ячейка — то есть сломал бы протокол молча.
        """
        process = self._process
        if not self._awaiting or process is None or process.stdin is None:
            return False
        self._awaiting = False
        process.stdin.write(
            json.dumps({"kind": "input", "text": text}, ensure_ascii=False).encode() + b"\n",
        )
        await process.stdin.drain()
        return True

    async def _settle_quiet(self) -> None:
        """Дожидается, пока ядро домолчит после остановленной ячейки.

        Хвост прерванной ячейки — её `done` — приходит уже после того, как
        читатель отвернулся. Не вычитав его, следующая ячейка получила бы
        чужой ответ вместо своего: именно так «Остановить» приводило к
        `KeyboardInterrupt` в выводе следующего запуска.
        """
        chore, self._quiet = self._quiet, None
        if chore is None:
            return
        with contextlib.suppress(Exception):
            await chore

    async def _interrupt(self, process: asyncio.subprocess.Process) -> list[LabOutput]:
        """Останавливает счёт: сперва вежливо, потом насовсем.

        SIGINT превращается внутри ячейки в KeyboardInterrupt, и переменные
        сессии остаются целы. Но прерванная ячейка всё равно допишет в канал
        своё `done`, и не вычитать его означает отдать чужой ответ следующему
        запуску.
        """
        with contextlib.suppress(ProcessLookupError):
            os.killpg(os.getpgid(process.pid), signal.SIGINT)
        if process.stdout is None:
            self._forget()
            return []
        try:
            return await asyncio.wait_for(drain(process.stdout), GRACE_SECONDS)
        except (TimeoutError, KernelGoneError, json.JSONDecodeError):
            self._forget()
            return []
