"""Жизненный цикл песочницы: контейнер на сессию.

Модуль работает в брокере — единственном месте системы, у которого есть сокет
Docker. Сокет Docker равносилен root на хосте, поэтому здесь действует одно
правило, важнее всех остальных:

    **ни одно поле конфигурации контейнера не собирается из пользовательского
    ввода.**

Имя образа, команда, точки монтирования, окружение, пределы — константы.
Идентификатор песочницы брокер выдаёт сам (`uuid4`), и все пути строятся
только из него; идентификатор сессии, который называет клиент, живёт в метке
контейнера и никогда не попадает ни в путь, ни в аргумент. Поэтому обход
каталогов и подстановка команд здесь не «маловероятны», а невозможны по
построению.

Что существует — знает Docker, а не память процесса. Метки на контейнерах и
есть реестр: брокер переживает перезапуск, не теряя ни одной песочницы и не
оставляя ни одной сироты.
"""

import asyncio
import contextlib
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import docker
from docker.errors import APIError, NotFound
from docker.models.containers import Container

from app.core.logging import get_logger
from app.features.lab.broker.disk import (
    SHARED_ROOT,
    TOUCH_ROOT,
    ensure_shared,
    forget_touch,
    shared_dir,
)
from app.features.lab.broker.layout import (
    AGENT_SOCKET,
    KIND_SANDBOX,
    LABEL_BORN,
    LABEL_FLAVOR,
    LABEL_KEY,
    LABEL_KIND,
    LABEL_OWNER,
    LABEL_UID,
    PACKAGES_ROOT,
    RUN_ROOT,
    SANDBOX_IMAGE,
    SPARK_IMAGE,
    Flavor,
)
from app.features.lab.broker.recipe import FLAVORS, container_key, container_recipe
from app.features.lab.limits import (
    MEMORY_FLOOR_MB,
)

log = get_logger(__name__)


class CapacityError(RuntimeError):
    """Мест нет: кончились песочницы или память."""


def available_mb() -> int:
    """Свободная память хоста в мегабайтах.

    `MemAvailable` читается из `/proc/meminfo`, который не разделён
    пространствами имён: брокер видит настоящую память машины, а не свой
    контейнер. Это и делает ёмкость адаптивной — она растёт, когда память
    свободна, и сжимается, когда её занял кто-то другой.
    """
    with Path("/proc/meminfo").open(encoding="utf-8") as meminfo:
        for line in meminfo:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    return 0  # pragma: no cover — строка есть на любом живом ядре


@dataclass(frozen=True, slots=True)
class Sandbox:
    """Живая песочница одной сессии."""

    id: str
    # Читатель и язык — то, что отличает один контейнер от другого.
    key: str
    owner: str
    uid: int
    born: float
    container: str
    flavor: Flavor = "python"
    # Образ, из которого она поднята. Нужен, чтобы отличить песочницу с
    # прежним учебным ядром от свежей: правка ядра доезжает до читателя
    # только вместе с новым контейнером.
    image: str = ""

    @property
    def socket(self) -> Path:
        """Путь к сокету агента на стороне брокера."""
        return RUN_ROOT / self.id / AGENT_SOCKET


# Сколько раз уборка не удалась. Молчаливая неудача — то, чем заполняются
# диски: каталог остаётся, счётчик не растёт, и узнать об этом можно только
# по месту на диске. Значение читают метрики.
cleanup_failures = 0


def _erase(path: Path) -> bool:
    """Удаляет каталог сессии и честно сообщает, удалось ли.

    `ignore_errors` здесь недопустим. Ровно так и терялись тома с пакетами:
    установщик работал под чужим пользователем, каталоги внутри оставались
    неудаляемыми, а уборка молчала об этом.
    """
    global cleanup_failures  # noqa: PLW0603 — счётчик процесса
    if not path.exists():
        return False
    with contextlib.suppress(OSError):
        path.chmod(0o700)
    problems: list[str] = []
    shutil.rmtree(path, onexc=lambda _f, target, error: problems.append(f"{target}: {error}"))
    if problems or path.exists():
        cleanup_failures += 1
        log.warning("lab_cleanup_failed", path=str(path), problems=problems[:3])
        return False
    return True


def _describe(container: Container) -> Sandbox:
    """Собирает песочницу из меток контейнера."""
    labels = container.labels or {}
    return Sandbox(
        id=container.name.removeprefix("lab-sb-"),
        key=labels.get(LABEL_KEY, ""),
        owner=labels.get(LABEL_OWNER, ""),
        uid=int(labels.get(LABEL_UID, "0")),
        born=float(labels.get(LABEL_BORN, "0")),
        container=container.id,
        flavor="pyspark" if labels.get(LABEL_FLAVOR) == "pyspark" else "python",
        # Из уже полученного описания контейнера, без второго обращения к
        # Docker: `container.image` сходил бы за ним по сети сокета.
        image=str(container.attrs.get("Image", "")),
    )


class SandboxPark:
    """Все песочницы стенда: их создание, учёт и уборка."""

    def __init__(self, capacity: int, uid_base: int, uid_count: int) -> None:
        self._docker = docker.from_env()
        self._capacity = capacity
        self._uid_base = uid_base
        self._uid_count = uid_count
        self._lock = asyncio.Lock()

    # --- Чтение состояния ------------------------------------------------

    async def alive(self) -> list[Sandbox]:
        """Песочницы, которые существуют прямо сейчас, по данным Docker."""
        containers = await asyncio.to_thread(
            self._docker.containers.list,
            all=True,
            filters={"label": f"{LABEL_KIND}={KIND_SANDBOX}"},
        )
        return [_describe(container) for container in containers]

    async def current_image(self, flavor: Flavor) -> str:
        """Образ, из которого песочницы этого вида поднимаются сейчас.

        Пустая строка означает «судить не по чему»: образа с таким именем на
        хосте нет, и объявлять из-за этого все живые песочницы устаревшими
        значило бы гасить работающий стенд из-за опечатки в переменной.
        """
        name = SPARK_IMAGE if flavor == "pyspark" else SANDBOX_IMAGE
        try:
            image = await asyncio.to_thread(self._docker.images.get, name)
        except (NotFound, APIError):
            return ""
        return str(image.id)

    async def find(self, owner: str, flavor: Flavor = "python") -> Sandbox | None:
        """Песочница читателя для этого языка, если она есть и работает."""
        key = container_key(owner, flavor)
        containers = await asyncio.to_thread(
            self._docker.containers.list,
            filters={
                "label": [f"{LABEL_KIND}={KIND_SANDBOX}", f"{LABEL_KEY}={key}"],
                "status": "running",
            },
        )
        return _describe(containers[0]) if containers else None

    async def usage(self, sandbox: Sandbox) -> dict[str, float]:
        """Потребление песочницы по данным cgroup.

        Читается у Docker, а не у агента: агент живёт в том же контейнере, что
        и код читателя, и тот вправе его убить или заменить ответ. Числа
        cgroup изнутри подделать нельзя.
        """
        try:
            container = await asyncio.to_thread(self._docker.containers.get, sandbox.container)
            stats: dict[str, Any] = await asyncio.to_thread(container.stats, stream=False)
        except (NotFound, APIError):
            return {}

        cpu = stats.get("cpu_stats", {}).get("cpu_usage", {}).get("total_usage", 0)
        memory = stats.get("memory_stats", {})
        return {
            "cpu_seconds": cpu / 1e9,
            "memory_bytes": float(memory.get("usage", 0)),
            "memory_peak_bytes": float(memory.get("max_usage", memory.get("usage", 0))),
        }

    # --- Создание --------------------------------------------------------

    async def create(self, owner: str, flavor: Flavor = "python") -> Sandbox:
        """Поднимает песочницу сессии.

        Под замком целиком: между проверкой свободного места и запуском
        контейнера не должно помещаться другого запуска, иначе потолок
        ёмкости обходится двумя одновременными запросами.

        Место считается по разновидности: песочница со Spark занимает вшестеро
        больше памяти, и допускать её по мерке обычной значило бы обещать
        память, которой нет.
        """
        async with self._lock:
            existing = await self.find(owner, flavor)
            if existing is not None:
                return existing

            taken = await self.alive()
            if len(taken) >= self._capacity:
                message = "все песочницы стенда заняты"
                raise CapacityError(message)
            free = available_mb()
            estimate = int(FLAVORS[flavor]["estimate_mb"])
            if free - estimate < MEMORY_FLOOR_MB:
                message = f"на стенде кончилась память: свободно {free} МБ"
                raise CapacityError(message)

            uid = self._free_uid({item.uid for item in taken})
            return await asyncio.to_thread(self._start, owner, uid, flavor)

    def _free_uid(self, taken: set[int]) -> int:
        """Свободный пользователь из выделенного диапазона.

        Свой uid каждой песочнице — защита в глубину: пространства имён и так
        разделяют контейнеры, но при побеге через уязвимость ядра общий
        пользователь означал бы общий доступ ко всему, что он открыл.
        """
        for offset in range(self._uid_count):
            candidate = self._uid_base + offset
            if candidate not in taken:
                return candidate
        message = "свободных пользователей не осталось"  # pragma: no cover
        raise CapacityError(message)  # pragma: no cover

    def _start(self, owner: str, uid: int, flavor: Flavor) -> Sandbox:
        """Синхронная часть запуска: каталоги и сам контейнер."""
        sandbox_id = uuid.uuid4().hex
        run_dir = RUN_ROOT / sandbox_id
        packages = PACKAGES_ROOT / sandbox_id

        # Каталоги открыты на запись всем, и это не небрежность, а следствие
        # выбора: сменить владельца мог бы только процесс с CAP_CHOWN, а
        # брокер работает без единой capability — непривилегированному
        # пользователю Docker их всё равно не выдаёт.
        #
        # Кросс-арендной дырой это не становится. Каждый каталог достижим
        # ровно двумя путями: изнутри своей песочницы, которой он приезжает
        # точкой монтирования, и у брокера. Соседняя песочница его не видит —
        # у неё нет ни такой точки монтирования, ни пути к ней. Родительские
        # каталоги на хосте закрыты (0700) и принадлежат брокеру. Право записи
        # снимается сразу после подъёма — см. брокер.
        for path in (run_dir, packages):
            path.mkdir(parents=True, exist_ok=False)
            path.chmod(0o777)
        # Общий каталог читателя переживает свои песочницы: он на человека, а
        # не на сессию, и создаётся ровно один раз.
        ensure_shared(owner)

        born = time.time()
        container = self._docker.containers.run(
            **container_recipe(sandbox_id, container_key(owner, flavor), owner, uid, born, flavor),
        )
        log.info("lab_sandbox_started", sandbox=sandbox_id, uid=uid, owner=owner, flavor=flavor)
        return Sandbox(
            id=sandbox_id,
            key=container_key(owner, flavor),
            owner=owner,
            uid=uid,
            born=born,
            container=container.id,
            flavor=flavor,
        )

    # --- Уборка ----------------------------------------------------------

    async def destroy(self, sandbox: Sandbox) -> None:
        """Убирает песочницу целиком: контейнер, каталоги, том с пакетами."""
        await asyncio.to_thread(self._remove, sandbox)

    def _remove(self, sandbox: Sandbox) -> None:
        """Синхронная уборка. Порядок обязателен: сперва контейнер."""
        try:
            container = self._docker.containers.get(sandbox.container)
            container.remove(force=True)
        except NotFound:
            pass
        except APIError as error:
            log.warning("lab_sandbox_remove_failed", sandbox=sandbox.id, error=str(error))

        # Каталоги удаляются после контейнера: пока он жив, он держит в них
        # открытые файлы, и удаление оставило бы половину. Право записи
        # возвращается перед удалением: оно снимается после подъёма песочницы,
        # и без него не удалить даже собственный сокет.
        for path in (RUN_ROOT / sandbox.id, PACKAGES_ROOT / sandbox.id):
            _erase(path)
        forget_touch(sandbox.id)
        log.info("lab_sandbox_removed", sandbox=sandbox.id)

    async def sweep_shared(self, owners: set[str]) -> int:
        """Убирает общие каталоги читателей, которых на стенде уже нет.

        Сравнение по отпечатку, а не по имени: имени владельца на диске нет —
        оно приходит снаружи, и в путь не подставляется.
        """
        return await asyncio.to_thread(self._sweep_shared, owners)

    @staticmethod
    def _sweep_shared(owners: set[str]) -> int:
        """Синхронная часть уборки общих каталогов."""
        live = {shared_dir(owner).name for owner in owners}
        removed = 0
        try:
            existing = list(SHARED_ROOT.iterdir())
        except OSError:
            return 0
        for path in existing:
            if path.name in live or not path.is_dir():
                continue
            if _erase(path):
                removed += 1
        return removed

    async def orphans(self) -> int:
        """Убирает каталоги, за которыми не стоит ни одного контейнера.

        Нужна после падения брокера посреди уборки: контейнер уже снят, а
        каталог остался. Без сверки такие каталоги копятся до заполнения
        диска — то есть ровно до отказа всего стенда.
        """
        live = {item.id for item in await self.alive()}
        removed = 0
        if TOUCH_ROOT.exists():
            for mark in TOUCH_ROOT.iterdir():
                if mark.name not in live:
                    forget_touch(mark.name)
        for root in (RUN_ROOT, PACKAGES_ROOT):
            if not root.exists():
                continue
            for path in root.iterdir():
                if path.name in live or not path.is_dir():
                    continue
                if _erase(path):
                    removed += 1
        if removed:
            log.info("lab_orphans_removed", count=removed)
        return removed
