"""Рецепт контейнера песочницы: изоляция, пределы, тома и метки.

Единственное место, где задаётся изоляция, и читать его надо целиком. Ни одно
поле не собирается из пользовательского ввода: только из выданного брокером
идентификатора и констант.
"""

import hashlib
from typing import Any, Final

from docker.types import Ulimit

from app.features.lab.broker.disk import shared_dir
from app.features.lab.broker.layout import (
    KIND_SANDBOX,
    LABEL_BORN,
    LABEL_FLAVOR,
    LABEL_KEY,
    LABEL_KIND,
    LABEL_OWNER,
    LABEL_UID,
    MOUNT_PACKAGES,
    MOUNT_RUN,
    MOUNT_SHARED,
    PACKAGES_ROOT,
    RUN_ROOT,
    SANDBOX_HOME,
    SANDBOX_IMAGE,
    SPARK_IMAGE,
    Flavor,
)
from app.features.lab.limits import (
    SANDBOX_CPUS,
    SANDBOX_ESTIMATE_MB,
    SANDBOX_FSIZE_MB,
    SANDBOX_MEMORY_MB,
    SANDBOX_NOFILE,
    SANDBOX_PIDS,
    SANDBOX_TMPFS_MB,
    SPARK_CPUS,
    SPARK_ESTIMATE_MB,
    SPARK_MEMORY_MB,
    SPARK_NOFILE,
    SPARK_PIDS,
    SPARK_TMPFS_MB,
)

# Что различается между разновидностями: образ, память, доля процессора,
# число процессов, размер временной файловой системы и оценка для допуска.
# Всё остальное в описании контейнера — включая изоляцию — общее, и это
# намеренно: разновидность влияет на цену, а не на границы.
FLAVORS: Final[dict[str, dict[str, Any]]] = {
    "python": {
        "image": SANDBOX_IMAGE,
        "memory_mb": SANDBOX_MEMORY_MB,
        "cpus": SANDBOX_CPUS,
        "pids": SANDBOX_PIDS,
        "tmpfs_mb": SANDBOX_TMPFS_MB,
        "nofile": SANDBOX_NOFILE,
        "estimate_mb": SANDBOX_ESTIMATE_MB,
    },
    "pyspark": {
        "image": SPARK_IMAGE,
        "memory_mb": SPARK_MEMORY_MB,
        "cpus": SPARK_CPUS,
        # JVM заводит десятки потоков ещё до первой ячейки: с бюджетом
        # обычной песочницы Spark не поднимается вовсе.
        "pids": SPARK_PIDS,
        # Spark пишет промежуточные файлы на локальный диск — у песочницы это
        # её собственная tmpfs, и места ей нужно больше.
        "tmpfs_mb": SPARK_TMPFS_MB,
        "nofile": SPARK_NOFILE,
        "estimate_mb": SPARK_ESTIMATE_MB,
    },
}


def flavor_of(language: str) -> Flavor:
    """Разновидность песочницы для языка. Неизвестный язык считается Python."""
    return "pyspark" if language == "pyspark" else "python"


def volumes(sandbox_id: str, owner: str) -> dict[str, dict[str, str]]:
    """Что песочница видит на диске.

    Три точки монтирования и три разные роли: управление, данные читателя,
    пакеты. Смешивать их нельзя — канал управления не должен лежать там, куда
    пишет код читателя, а пакеты ставит вовсе другой контейнер.
    """
    return {
        str(RUN_ROOT / sandbox_id): {"bind": MOUNT_RUN, "mode": "rw"},
        # Общий каталог читателя: один на человека, а не на песочницу. Так
        # `lab.put` в ноутбуке Python доезжает до `lab.get` в ноутбуке
        # PySpark — это два разных контейнера одного читателя.
        str(shared_dir(owner)): {"bind": MOUNT_SHARED, "mode": "rw"},
        # Пакеты только на чтение: ставит их отдельный контейнер, а песочница
        # ими лишь пользуется.
        str(PACKAGES_ROOT / sandbox_id): {"bind": MOUNT_PACKAGES, "mode": "ro"},
    }


def container_recipe(  # noqa: PLR0917 — описание контейнера, а не вызов с забытым аргументом
    sandbox_id: str,
    key: str,
    owner: str,
    uid: int,
    born: float,
    flavor: Flavor,
) -> dict[str, Any]:
    """Описание контейнера песочницы.

    Единственное место, где задаётся изоляция, и читать его надо целиком. Ни
    одно поле не собирается из пользовательского ввода: только из выданного
    брокером `sandbox_id` и констант. Идентификатор сессии и владелец
    попадают лишь в метки, где не значат ничего, кроме подписи.
    """
    recipe = FLAVORS[flavor]
    return {
        "image": recipe["image"],
        "name": f"lab-sb-{sandbox_id}",
        "detach": True,
        # --- Изоляция ---
        # Свой пользователь у каждой песочницы. Пространства имён и так
        # разделяют контейнеры; общий пользователь стал бы общим доступом при
        # побеге через уязвимость ядра.
        "user": f"{uid}:{uid}",
        # Сети нет вовсе. Не правило фильтрации, которое можно обойти, а
        # отсутствие интерфейсов: обращаться из ячейки некуда.
        "network_mode": "none",
        "read_only": True,
        "cap_drop": ["ALL"],
        "security_opt": ["no-new-privileges:true"],
        # Своё пространство IPC: разделяемая память соседям не видна.
        "ipc_mode": "private",
        # --- Пределы ---
        "pids_limit": recipe["pids"],
        "mem_limit": f"{recipe['memory_mb']}m",
        # Равно пределу памяти — значит свопа нет. Иначе предел памяти
        # превращается в предел скорости.
        "memswap_limit": f"{recipe['memory_mb']}m",
        "nano_cpus": int(float(recipe["cpus"]) * 1e9),
        "ulimits": [
            Ulimit(name="nofile", soft=recipe["nofile"], hard=recipe["nofile"]),
            Ulimit(
                name="fsize",
                soft=SANDBOX_FSIZE_MB * 1024 * 1024,
                hard=SANDBOX_FSIZE_MB * 1024 * 1024,
            ),
            Ulimit(name="core", soft=0, hard=0),
        ],
        # Единственное место записи — своя временная файловая система с
        # потолком, и та учитывается в память контейнера. Диск хоста песочнице
        # недостижим, поэтому исчерпать его нельзя.
        "tmpfs": {
            SANDBOX_HOME: (
                f"rw,nosuid,nodev,noexec,size={recipe['tmpfs_mb']}m,mode=0700,uid={uid}"
            ),
        },
        "volumes": volumes(sandbox_id, owner),
        # init перехватывает сирот: код читателя вправе наплодить потомков, и
        # без него они остались бы зомби в контейнере.
        "init": True,
        "environment": {
            "SANDBOX_HOME": SANDBOX_HOME,
            "HOME": SANDBOX_HOME,
            "PYTHONUNBUFFERED": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        "labels": {
            LABEL_KIND: KIND_SANDBOX,
            LABEL_KEY: key,
            LABEL_OWNER: owner,
            LABEL_UID: str(uid),
            LABEL_BORN: str(born),
            LABEL_FLAVOR: flavor,
        },
    }


def container_key(owner: str, flavor: Flavor) -> str:
    """Ключ контейнера: читатель и язык.

    Отпечаток, а не сам владелец: имя приходит снаружи, из cookie и
    заголовков, и подставлять его в метку контейнера значило бы отдать её
    тому, кто прислал запрос.
    """
    return f"{hashlib.sha256(owner.encode()).hexdigest()[:16]}:{flavor}"
