"""Хозяйство брокера: парк песочниц, очередь исполнения и сборщик."""

import asyncio
import time
from typing import Annotated, Final

import httpx
from fastapi import Depends

from app.core.logging import get_logger
from app.features.lab.broker import disk
from app.features.lab.broker.installer import Installer
from app.features.lab.broker.layout import RUN_ROOT, Flavor
from app.features.lab.broker.sandbox import (
    CapacityError,
    Sandbox,
    SandboxPark,
)
from app.features.lab.limits import (
    HARD_TTL_SECONDS,
    IDLE_TTL_SECONDS,
    MAX_SANDBOXES,
    QUEUE_DEPTH,
    QUEUE_WAIT_SECONDS,
    UID_BASE,
    UID_COUNT,
)

log = get_logger(__name__)

# Сколько ждать, пока агент в поднятом контейнере создаст свой сокет.
AGENT_READY_SECONDS: Final = 30.0
# Сколько песочница должна простоять нетронутой, чтобы её вытеснили ради
# нового читателя. Меньше — качели, при которых сессии выбивают друг друга.
EVICT_IDLE_SECONDS: Final = 120.0
# Сколько ждать ответа о занятости песочницы. Это проба живого агента: не
# ответил за секунду — значит, прерывать в нём нечего.
BUSY_TIMEOUT_SECONDS: Final = 2.0
# Адрес в строке запроса не значит ничего: соединение идёт по сокету.
AGENT_BASE: Final = "http://sandbox"


class Broker:
    """Хозяйство брокера: парк песочниц, очередь и сборщик."""

    def __init__(self) -> None:
        self.park = SandboxPark(MAX_SANDBOXES, UID_BASE, UID_COUNT)
        self.installer = Installer()
        # Одновременных запусков на стенд. Ограничение по процессорам, а не по
        # песочницам: спящая сессия ничего не стоит, считающая стоит ядра.
        self._slots = asyncio.Semaphore(QUEUE_DEPTH)
        self._waiting = 0
        self._touched: dict[str, float] = {}
        self._clients: dict[str, httpx.AsyncClient] = {}

    # --- Очередь ---------------------------------------------------------

    async def acquire(self) -> None:
        """Занимает место в очереди или отказывает за отведённое время.

        Захват и отпускание раздельные, а не менеджером контекста, намеренно:
        отказ обязан случиться до того, как уйдут заголовки ответа. Отказ
        внутри уже начатого потока клиент видит обрывом соединения, а не
        причиной, — ровно этим прежний исполнитель и сообщал о занятости.
        """
        self._waiting += 1
        try:
            await asyncio.wait_for(self._slots.acquire(), QUEUE_WAIT_SECONDS)
        except TimeoutError as error:
            message = "стенд занят: очередь на исполнение полна"
            raise CapacityError(message) from error
        finally:
            self._waiting -= 1

    def release(self) -> None:
        """Отпускает место в очереди."""
        self._slots.release()

    def idle(self, sandbox_id: str) -> float:
        """Сколько секунд к песочнице не обращались.

        Память брокера спрашивается первой, диск — вторым. Второе и важно:
        после перезапуска брокера память пуста, и без отметки на диске каждая
        живая песочница получала бы полный срок простоя заново.
        """
        known = self._touched.get(sandbox_id)
        if known is not None:
            return time.monotonic() - known
        stamped = disk.touched_at(sandbox_id)
        return 0.0 if stamped is None else max(time.time() - stamped, 0.0)

    @property
    def waiting(self) -> int:
        """Сколько запросов ждёт места прямо сейчас."""
        return self._waiting

    # --- Песочницы -------------------------------------------------------

    async def ensure(self, owner: str, flavor: Flavor = "python") -> Sandbox:
        """Песочница читателя для этого языка: найденная, проверенная или новая.

        Одна на читателя и язык, а не на сессию. Сессий у читателя на одной
        странице десяток — ноутбук, консоль, задание на каждый разбор, — и
        контейнер на каждую означал бы гигабайт памяти на открытую вкладку.
        Внутри одного ядра сессии разделены областями видимости: переменные
        не пересекаются, а стоит это килобайты.

        Найденная песочница ещё не значит живая. Код читателя работает под тем
        же пользователем и в том же пространстве процессов, что и агент, — и
        вправе его убить. Контейнер при этом продолжает числиться работающим:
        внутри него жив init.

        Поэтому существующая песочница проверяется пробой, и мёртвая
        заменяется новой. Повтор здесь безопасен: состояние сессии всё равно
        погибло вместе с агентом, и терять нечего.
        """
        sandbox = await self.park.find(owner, flavor)
        if sandbox is not None:
            self.guard(sandbox, owner)
            if await self._responds(sandbox):
                self._mark(sandbox.id)
                return sandbox
            log.info("lab_sandbox_unresponsive", sandbox=sandbox.id)
            await self.forget(sandbox)

        try:
            fresh = await self.park.create(owner, flavor)
        except CapacityError:
            # Мест нет — но, возможно, они заняты брошенными вкладками.
            # Освобождаем самую давно нетронутую и пробуем ещё раз.
            if not await self._evict():
                raise
            fresh = await self.park.create(owner, flavor)
        await self._await_agent(fresh)
        self.guard(fresh, owner)
        self._mark(fresh.id)
        return fresh

    def _mark(self, sandbox_id: str) -> None:
        """Отмечает обращение и в памяти, и на диске."""
        self._touched[sandbox_id] = time.monotonic()
        disk.touch(sandbox_id)

    async def _evict(self) -> bool:
        """Освобождает место, погасив самую давно нетронутую песочницу.

        Простой в пятнадцать минут — срок для спокойного стенда. Под нагрузкой
        он означает, что вкладка, закрытая две минуты назад, держит место
        живому читателю: контейнер её жив, обращений к нему нет, и ждать
        полного срока незачем.

        Порог не ноль намеренно. Вытеснить сессию, к которой обращались только
        что, значило бы отнять её у читателя, который сейчас пишет ячейку, —
        и получить качели, где две сессии выбивают друг друга по кругу.
        """
        candidates = [
            (self.idle(sandbox.id), sandbox)
            for sandbox in await self.park.alive()
        ]
        idle, oldest = max(candidates, default=(0.0, None))
        if oldest is None or idle < EVICT_IDLE_SECONDS:
            return False
        log.info("lab_sandbox_evicted", sandbox=oldest.id, idle_seconds=int(idle))
        await self.forget(oldest)
        return True

    @staticmethod
    def guard(sandbox: Sandbox, owner: str) -> None:
        """Отказывает чужому.

        Владение проверяет и API, но брокер не вправе полагаться на чужую
        проверку: он последний, кто может отличить читателя от читателя.
        """
        if sandbox.owner != owner:
            message = "песочница принадлежит другому читателю"
            raise PermissionError(message)

    async def _responds(self, sandbox: Sandbox) -> bool:
        """Отвечает ли агент песочницы. Проба стоит доли миллисекунды."""
        if not sandbox.socket.exists():
            return False
        try:
            answer = await self.client(sandbox).get("/health", timeout=3)
        except (httpx.HTTPError, OSError):
            return False
        return answer.status_code == httpx.codes.OK

    async def _await_agent(self, sandbox: Sandbox) -> None:
        """Ждёт, пока агент создаст свой сокет, и запирает каталог.

        Каталог сокета — единственная точка, где песочница касалась настоящего
        диска хоста: точка монтирования нужна, чтобы брокер дотянулся до
        сокета. Пока право записи оставалось, код читателя мог наполнить диск
        хоста файлами — предела на их число нет, а `RLIMIT_FSIZE` ограничивает
        каждый файл, но не количество.

        После появления сокета писать туда больше нечего, и право снимается.
        Соединяться это не мешает: `connect` проверяет права на сам сокет, а не
        на каталог, зато создать или удалить файл в каталоге без права записи
        нельзя. Записываемого диска у песочницы не остаётся вовсе.
        """
        deadline = time.monotonic() + AGENT_READY_SECONDS
        while time.monotonic() < deadline:
            if sandbox.socket.exists():
                await asyncio.to_thread((RUN_ROOT / sandbox.id).chmod, 0o555)
                return
            await asyncio.sleep(0.05)
        await self.park.destroy(sandbox)
        message = "песочница не поднялась за отведённое время"
        raise CapacityError(message)

    def client(self, sandbox: Sandbox) -> httpx.AsyncClient:
        """Клиент к агенту песочницы поверх её сокета."""
        existing = self._clients.get(sandbox.id)
        if existing is not None:
            return existing
        created = httpx.AsyncClient(
            transport=httpx.AsyncHTTPTransport(uds=str(sandbox.socket)),
            base_url=AGENT_BASE,
        )
        self._clients[sandbox.id] = created
        return created

    async def forget(self, sandbox: Sandbox) -> None:
        """Убирает песочницу и всё, что о ней помнилось."""
        client = self._clients.pop(sandbox.id, None)
        if client is not None:
            await client.aclose()
        self._touched.pop(sandbox.id, None)
        await self.park.destroy(sandbox)

    # --- Сборщик ---------------------------------------------------------

    async def _busy(self, sandbox: Sandbox) -> bool:
        """Считает ли песочница ячейку прямо сейчас.

        Молчание агента считается незанятостью: не ответивший агент — это не
        работа, которую жалко прервать, а песочница, которую пора убрать.
        """
        try:
            health = await self.client(sandbox).get("/health", timeout=BUSY_TIMEOUT_SECONDS)
            health.raise_for_status()
        except (httpx.HTTPError, OSError):
            return False
        return bool(health.json().get("busy", False))

    async def reap(self) -> int:
        """Гасит просроченные песочницы и убирает сирот.

        Два срока, и оба обязательны. Простой ловит брошенные вкладки:
        «Рестарт» в ноутбуке меняет идентификатор сессии, не сообщая об этом
        никому. Жёсткий срок ловит обратное — сессию, которую держат живой
        запросом раз в минуту, чтобы не отдавать место.

        Третья причина — образ. Контейнер выбирает образ в момент рождения, и
        песочница живёт со своим учебным ядром до конца сессии: до четырёх
        часов. Всё это время исправленное ядро уже выкачено, а читатель
        по-прежнему видит прежнее поведение — и никакой разницы между «не
        починили» и «не доехало» для него нет. Поэтому песочница с прежним
        образом гасится, как только освободится.
        """
        wall = time.time()
        removed = 0
        current: dict[str, str] = {}
        for sandbox in await self.park.alive():
            idle = self.idle(sandbox.id)
            age = wall - sandbox.born
            if idle > IDLE_TTL_SECONDS or age > HARD_TTL_SECONDS:
                log.info(
                    "lab_sandbox_expired",
                    sandbox=sandbox.id,
                    idle_seconds=int(idle),
                    age_seconds=int(age),
                )
                await self.forget(sandbox)
                removed += 1
                continue

            if sandbox.flavor not in current:
                current[sandbox.flavor] = await self.park.current_image(sandbox.flavor)
            fresh = current[sandbox.flavor]
            if not fresh or not sandbox.image or sandbox.image == fresh:
                continue
            # Считающую ячейку не трогаем: её вывод пропал бы на середине, и
            # читатель увидел бы обрыв вместо результата. Она досчитается, и
            # песочница попадёт под ту же проверку через полминуты.
            if await self._busy(sandbox):
                continue
            log.info("lab_sandbox_outdated", sandbox=sandbox.id, flavor=sandbox.flavor)
            await self.forget(sandbox)
            removed += 1

        await self.park.orphans()
        # Общие каталоги читателей, у которых не осталось ни одной песочницы.
        # Каталог переживает отдельную сессию намеренно — иначе `lab.put` в
        # ноутбуке Python не дожил бы до `lab.get` в ноутбуке PySpark, — но
        # читателя, ушедшего со стенда, он пережить не должен.
        await self.park.sweep_shared({sandbox.owner for sandbox in await self.park.alive()})
        # Записи о песочницах, которых больше нет: брокер мог перезапуститься,
        # контейнер — упасть, а отметка о нём остаться.
        live = {sandbox.id for sandbox in await self.park.alive()}
        for stale in set(self._touched) - live:
            self._touched.pop(stale, None)
            client = self._clients.pop(stale, None)
            if client is not None:
                await client.aclose()
        return removed

    async def close(self) -> None:
        """Закрывает соединения с агентами при остановке брокера."""
        for client in self._clients.values():
            await client.aclose()
        self._clients.clear()


broker = Broker()


def get_broker() -> Broker:
    """Зависимость: хозяйство брокера."""
    return broker


BrokerDep = Annotated[Broker, Depends(get_broker)]
