"""Установка пакетов: отдельный контейнер, только колёса, только зеркало.

Три решения делают установку безопасной, и все три важны.

**Только колёса.** `pip install --only-binary=:all:` исключает сборку из
исходников, а значит и выполнение `setup.py` — то есть произвольного кода
автора пакета с правами установщика. Пакет без колеса не ставится, и это
осознанный отказ: возможность собрать что угодно из исходников равносильна
разрешению выполнить что угодно.

**Отдельный контейнер.** Установка идёт не в песочнице читателя. У песочницы
нет сети вовсе, и появиться она не должна: код читателя не получает выхода
наружу ни на секунду. Устанавливающий контейнер живёт минуты, не исполняет
кода читателя и умирает сразу после.

**Требование собирается заново, а не пересылается.** Имя пакета — единственное
пользовательское значение во всей цепочке, доходящее до аргументов команды.
Оно разбирается строгим выражением и собирается обратно из разобранных частей.
Строка читателя не попадает в `argv` никогда, даже проверенная: проверка
ошибается, пересборка — нет.
"""

import asyncio
import contextlib
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import docker
from docker.errors import APIError, NotFound

from app.core.logging import get_logger
from app.features.lab.broker.layout import (
    KIND_INSTALLER,
    LABEL_KEY,
    LABEL_KIND,
    LABEL_OWNER,
    PACKAGES_ROOT,
)
from app.features.lab.broker.sandbox import Sandbox
from app.features.lab.limits import (
    INSTALL_CPUS,
    INSTALL_MEMORY_MB,
    INSTALL_PIDS,
    INSTALL_TIMEOUT_SECONDS,
    INSTALL_VOLUME_MB,
    INSTALL_WRITE_BPS,
)
from app.features.lab.requirements import parse_requirements

log = get_logger(__name__)

INSTALLER_IMAGE: Final = "shakhbanov-lab-installer"
MIRROR_NETWORK: Final = "shakhbanov_lab_mirror"
MIRROR_INDEX: Final = "http://lab-mirror/simple/"
MIRROR_HOST: Final = "lab-mirror"
TARGET: Final = "/target"
BLOCK_DEVICE: Final = "/dev/sda"

class InstallError(RuntimeError):
    """Установка не удалась: причина адресована читателю."""


@dataclass(frozen=True, slots=True)
class InstallReport:
    """Итог установки."""

    packages: list[str]
    bytes_written: int
    elapsed_ms: int
    log: str


def _reset(path: Path) -> None:
    """Опустошает том сессии: половина установки хуже её отсутствия."""
    shutil.rmtree(path, ignore_errors=True)
    path.mkdir(mode=0o755, parents=True, exist_ok=True)


def _size_of(path: Path) -> int:
    """Сколько занимает каталог целиком, в байтах."""
    total = 0
    for item in path.rglob("*"):
        if item.is_file() and not item.is_symlink():
            total += item.stat().st_size
    return total


class Installer:
    """Ставит пакеты в том сессии отдельным контейнером."""

    def __init__(self) -> None:
        self._docker = docker.from_env()

    async def install(self, sandbox: Sandbox, packages: list[str]) -> InstallReport:
        """Ставит пакеты и возвращает отчёт. Ошибка — с текстом для читателя."""
        requirements = parse_requirements(packages)
        target = PACKAGES_ROOT / sandbox.id
        before = await asyncio.to_thread(_size_of, target)
        started = time.perf_counter()

        output = await asyncio.to_thread(self._run, sandbox, target, requirements)
        after = await asyncio.to_thread(_size_of, target)
        elapsed = int((time.perf_counter() - started) * 1000)

        budget = INSTALL_VOLUME_MB * 1024 * 1024
        if after > budget:
            # Том выкидывается целиком: половина установки хуже её отсутствия,
            # потому что импорт такого пакета падает в середине.
            await asyncio.to_thread(_reset, target)
            message = (
                f"Пакеты не поместились: {after // 2**20} МБ при потолке "
                f"{INSTALL_VOLUME_MB} МБ. Установка отменена целиком."
            )
            raise InstallError(message)

        log.info(
            "lab_install_done",
            sandbox=sandbox.id,
            owner=sandbox.owner,
            packages=len(requirements),
            bytes=after - before,
            elapsed_ms=elapsed,
        )
        return InstallReport(
            packages=requirements,
            bytes_written=max(after - before, 0),
            elapsed_ms=elapsed,
            log=output,
        )

    def _run(self, sandbox: Sandbox, target: Path, requirements: list[str]) -> str:
        """Поднимает установщик и ждёт его. Синхронно: клиент Docker таков."""
        command = [
            "pip",
            "install",
            # Ключевое: без сборки из исходников, то есть без выполнения
            # setup.py произвольного автора.
            "--only-binary=:all:",
            "--no-cache-dir",
            "--no-input",
            "--disable-pip-version-check",
            "--no-warn-script-location",
            "--index-url",
            MIRROR_INDEX,
            "--target",
            TARGET,
            *requirements,
        ]
        container = self._docker.containers.run(
            image=INSTALLER_IMAGE,
            command=command,
            detach=True,
            name=f"lab-inst-{sandbox.id}-{int(time.time())}",
            # Под пользователем брокера, а не песочницы. Иначе pip создаёт
            # каталоги пакетов с правами 0755 от чужого uid, и брокер не может
            # их удалить: удаление файла требует записи в его каталог. Том
            # уезжает в песочницу только на чтение, и писать в него ей незачем.
            user=f"{os.getuid()}:{os.getgid()}",
            # Единственная сеть во всей системе, из которой вообще что-то
            # достижимо, — и в ней стоит только зеркало пакетов.
            network=MIRROR_NETWORK,
            read_only=True,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            pids_limit=INSTALL_PIDS,
            mem_limit=f"{INSTALL_MEMORY_MB}m",
            memswap_limit=f"{INSTALL_MEMORY_MB}m",
            nano_cpus=int(INSTALL_CPUS * 1e9),
            # Потолок скорости записи вместе с потолком времени даёт верхнюю
            # границу объёма даже если проверка размера почему-то не сработает.
            device_write_bps=[{"Path": BLOCK_DEVICE, "Rate": INSTALL_WRITE_BPS}],
            # Приватная временная файловая система своего контейнера, а не
            # общий /tmp хоста: контейнер живёт минуты и умирает вместе с ней.
            tmpfs={"/tmp": "rw,nosuid,nodev,size=512m"},  # noqa: S108  # nosec B108
            volumes={str(target): {"bind": TARGET, "mode": "rw"}},
            environment={
                "HOME": "/tmp",  # noqa: S108  # nosec B108
                "PIP_INDEX_URL": MIRROR_INDEX,
                # Зеркало отдаётся по http внутри закрытой сети; предупреждение
                # об этом только зашумляет вывод читателю.
                "PIP_TRUSTED_HOST": MIRROR_HOST,
            },
            labels={
                LABEL_KIND: KIND_INSTALLER,
                LABEL_KEY: sandbox.key,
                LABEL_OWNER: sandbox.owner,
            },
        )
        try:
            result = container.wait(timeout=INSTALL_TIMEOUT_SECONDS)
            output = str(container.logs(tail=200).decode("utf-8", errors="replace"))
        except Exception as error:
            # Сюда приходит и превышение времени: клиент Docker сообщает о нём
            # ошибкой чтения. Контейнер в этот момент ещё считает.
            with contextlib.suppress(APIError, NotFound):
                container.kill()
            message = f"Установка прервана: не уложилась в {INSTALL_TIMEOUT_SECONDS} с"
            raise InstallError(message) from error
        finally:
            with contextlib.suppress(APIError, NotFound):
                container.remove(force=True)

        if result.get("StatusCode", 1) != 0:
            raise InstallError(_explain(output))
        return output


def _explain(output: str) -> str:
    """Превращает вывод pip в одну строку, понятную читателю."""
    lowered = output.lower()
    if "no matching distribution" in lowered or "could not find a version" in lowered:
        return (
            "Пакет не найден или у него нет готового колеса для этой версии Python. "
            "Сборка из исходников в учебной среде не выполняется."
        )
    if "only-binary" in lowered:
        return "У пакета нет готового колеса — в учебной среде он недоступен."
    tail = [line for line in output.strip().splitlines() if line.strip()][-1:]
    return str(tail[0])[:300] if tail else "Установка не удалась."
