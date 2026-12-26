"""Окружение процесса-ядра и уборка за ним: переменные, каталоги сессии, пакеты читателя."""

import asyncio
import contextlib
import os
import signal
from pathlib import Path
from typing import Final

# Общий каталог читателя: сюда брокер монтирует том с результатами `lab.put`
# и каталогом наборов. Путь один на обе стороны — брокер знает его тем же
# именем.
SHARED_MOUNT: Final = "/run/lab-data"


# Рабочий каталог сессии. Лежит в tmpfs с потолком — единственном месте, куда
# код читателя вообще может писать. S108 здесь неприменим: это не общий
# /tmp хоста, а приватная временная файловая система своего контейнера, и
# никого, кроме самой сессии, в этом пространстве имён монтирования нет.
DEFAULT_HOME: Final = "/tmp/session"  # noqa: S108  # nosec B108


# Том с пакетами, установленными читателем. Приезжает только на чтение и
# только если установка была: писать в него из песочницы нельзя.
PACKAGES: Final = Path("/opt/session-packages")


# Потоков численных библиотек. Не производительность, а бюджет: полядра.
BLAS_THREADS: Final = 2


# Песочница с JVM: в ней живёт Spark, и правила уборки за ячейкой другие.
SPARK: Final = os.environ.get("LAB_FLAVOR") == "pyspark"


def kernel_environment() -> dict[str, str]:
    """Окружение ядра: только то, без чего не запустится Python.

    Ни строк подключения, ни ключей, ни токенов. Контейнер и так не получает
    ничего лишнего, но наследование окружения агента — привычка, за которую
    однажды платят: достаточно одной переменной, добавленной «на время».
    """
    home = os.environ.get("SANDBOX_HOME", DEFAULT_HOME)
    return {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": home,
        "TMPDIR": home,
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        # Общий каталог читателя. В песочнице он всегда в одном месте, но
        # знать это место лучше агента ядро не должно: в тестах агент
        # запускается без контейнера, и каталог там временный.
        "LAB_SHARED_DIR": os.environ.get("LAB_SHARED_DIR", SHARED_MOUNT),
        # Пакеты, установленные читателем, приезжают отдельным томом только на
        # чтение. Его нет — значит и переменной нет.
        **(
            {"PYTHONPATH": str(PACKAGES)}
            if PACKAGES.exists()
            else {}
        ),
        # Разновидность песочницы. Ядро по ней решает две вещи: ставить ли
        # предел адресного пространства (JVM с ним не поднимается) и класть ли
        # `spark` в область видимости. Значение приходит из образа, а не из
        # запроса: подменить его кодом ячейки нельзя.
        **(
            {"LAB_FLAVOR": "pyspark"}
            if SPARK
            else {}
        ),
        # Драйверу Spark нужен адрес, а сети у контейнера нет вовсе: петля —
        # единственное, к чему он может привязаться. Рабочие каталоги — во
        # временную файловую систему сессии: настоящий диск песочнице
        # недостижим, а `/tmp` открыт только на чтение.
        **(
            {
                "SPARK_LOCAL_IP": "127.0.0.1",
                "SPARK_LOCAL_DIRS": home,
                # Каталог временных файлов задаётся переменной, а не настройкой
                # Spark: первая JVM — это запускающий процесс, до которого
                # `spark.driver.extraJavaOptions` не доходит. Он делает
                # временный каталог в `/tmp` раньше всех настроек и умирает с
                # «Failed to create a temp directory (under /tmp)».
                "JAVA_TOOL_OPTIONS": f"-Djava.io.tmpdir={home}",
            }
            if SPARK
            else {}
        ),
        "MPLBACKEND": "Agg",
        "MPLCONFIGDIR": f"{home}/matplotlib",
        "OPENBLAS_NUM_THREADS": str(BLAS_THREADS),
        "OMP_NUM_THREADS": str(BLAS_THREADS),
        "MKL_NUM_THREADS": str(BLAS_THREADS),
        "NUMEXPR_NUM_THREADS": str(BLAS_THREADS),
    }


def discard(process: asyncio.subprocess.Process) -> None:
    """Гасит ядро со всем потомством и закрывает его каналы.

    Убивается группа, а не лидер: код читателя мог наплодить потомков.
    Синхронно намеренно — зовётся и из обработчика отмены, где любое ожидание
    вправе оборваться и оставить транспорт открытым.
    """
    with contextlib.suppress(ProcessLookupError):
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
    transport = getattr(process, "_transport", None)
    if transport is not None:
        with contextlib.suppress(OSError, RuntimeError):
            transport.close()


def sweep(process: asyncio.subprocess.Process) -> None:
    """Убирает потомков, оставшихся после ячейки.

    Форк-бомба упирается в предел процессов cgroup и на этом останавливается,
    но её потомки продолжают жить: ячейка закончилась штатно, и убивать группу
    целиком нельзя — в ней сидит и само ядро. Без уборки бюджет процессов
    остаётся выбранным до конца сессии, и следующая ячейка не может завести
    даже потока.

    Убираются все процессы группы ядра, кроме его самого. Группа своя у каждой
    песочницы, а песочница — у каждого читателя, поэтому задеть чужое нечем.

    В песочнице с JVM уборки нет вовсе. Там долгоживущий потомок — это не
    мусор, а сама среда: виртуальная машина Spark поднимается первой ячейкой и
    обязана дожить до последней. Уборка убивала её сразу после запуска, и
    вторая ячейка получала «functions does not exist in the JVM». Бюджет
    процессов там держит cgroup (`pids`), а зависшую ячейку — таймаут,
    который гасит группу целиком вместе с ядром.
    """
    if SPARK:
        return
    try:
        group = os.getpgid(process.pid)
    except ProcessLookupError:
        return
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == process.pid:
            continue
        with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
            if os.getpgid(pid) == group:
                os.kill(pid, signal.SIGKILL)
