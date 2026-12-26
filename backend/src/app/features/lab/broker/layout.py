"""Раскладка песочницы: метки контейнеров, каталоги, образы и точки монтирования.

Всё здесь — константы, и в этом смысл модуля: описание контейнера собирается
только из них и из выданного брокером идентификатора. Модуль ни от чего в
брокере не зависит, поэтому его читают и рецепт контейнера, и парк, и
установщик.
"""

import os
from pathlib import Path
from typing import Final, Literal

# Метки, по которым брокер узнаёт свои контейнеры среди всех остальных.
LABEL_KIND: Final = "org.shakhbanov.lab"
# Ключ контейнера: читатель и язык. Не сессия — сессий у читателя на одной
# странице десяток (ноутбук, консоль, задание на каждый разбор), и контейнер
# на каждую означал бы гигабайт памяти на одну открытую вкладку. Сессии живут
# внутри одного ядра отдельными областями видимости: они стоят килобайты.
LABEL_KEY: Final = "org.shakhbanov.lab.key"
LABEL_OWNER: Final = "org.shakhbanov.lab.owner"
LABEL_UID: Final = "org.shakhbanov.lab.uid"
LABEL_BORN: Final = "org.shakhbanov.lab.born"
LABEL_FLAVOR: Final = "org.shakhbanov.lab.flavor"
KIND_SANDBOX: Final = "sandbox"
KIND_INSTALLER: Final = "installer"

# Корень, общий у брокера и хоста по одному и тому же пути. Совпадение путей
# обязательно: Docker разрешает точки монтирования на хосте, а просит их
# брокер — расходись они, каждая песочница получила бы чужой каталог.
ROOT: Final = Path(os.environ.get("LAB_STATE_DIR", "/var/lib/lab"))
RUN_ROOT: Final = ROOT / "run"
PACKAGES_ROOT: Final = ROOT / "packages"

SANDBOX_IMAGE: Final = os.environ.get("LAB_SANDBOX_IMAGE", "shakhbanov-lab-sandbox")
SPARK_IMAGE: Final = os.environ.get("LAB_SPARK_IMAGE", "shakhbanov-lab-spark")
AGENT_SOCKET: Final = "agent.sock"

# Разновидность песочницы: обычная и с JVM для PySpark.
#
# Разновидность — не настройка, а отдельный образ со своими пределами. Spark
# требует вдвое больше памяти и целого ядра, и держать под это все песочницы
# значило бы вдвое сократить их число ради языка, на котором пишет меньшинство.
Flavor = Literal["python", "pyspark"]

# Внутренние точки монтирования песочницы. Константы, а не настройки: их
# знает и агент, и брокер, и расходиться им негде.
MOUNT_RUN: Final = "/run/sandbox"
MOUNT_PACKAGES: Final = "/opt/session-packages"
# Общий каталог читателя внутри песочницы. Имя знает и ядро: путь один на
# обе стороны, и держать его в двух местах разными строками нельзя.
MOUNT_SHARED: Final = "/run/lab-data"
# Каталог наборов, положенный сюда брокером: `lab.datasets()` и `lab.schema()`
# читают его отсюда. Сети у песочницы нет, спросить ей некого.
CATALOG_FILE: Final = "catalog.json"
SANDBOX_HOME: Final = "/tmp/session"  # noqa: S108  # nosec B108 — приватная tmpfs контейнера
