"""Сессия Spark в песочнице с JVM.

Сосед `worker.py` по каталогу, как и `charts`: ядро не импортирует `app` ни
одной строкой, и Spark этого правила не меняет.

Забота здесь одна — отложить подъём сессии до первого обращения к имени.
Всё остальное про Spark задаёт брокер снаружи: образ с JVM, вдвое больший
бюджет памяти, целое ядро процессора.
"""

import os
import tempfile
from typing import Any, Final

# Единственное место записи в песочнице: и Python, и JVM пишут только сюда.
#
# Берётся из `HOME`, а не из `SANDBOX_HOME`: в окружение ядра агент кладёт
# именно его. Ошибка стоила часа — Spark получал `spark.local.dir=/tmp`, то
# есть корень, открытый только на чтение, и умирал на первой же ячейке.
_HOME: Final = os.environ.get("HOME") or os.environ.get("SANDBOX_HOME") or tempfile.gettempdir()


class Lazy:
    """`spark` до первого обращения.

    Сессия Spark поднимается секунд за десять и держит JVM: создавать её на
    старте контейнера значило бы платить этим за каждую песочницу, включая ту,
    где читатель напечатал `2 + 2`. Здесь она создаётся при первом обращении к
    имени — то есть тогда, когда она действительно понадобилась, — и живёт до
    конца сессии, общая для всех ячеек.

    Прокси намеренно тонкий: `spark.read`, `spark.sql`, `spark.createDataFrame`
    — обращения к атрибуту, и все они проходят насквозь.
    """

    _session: Any = None

    def _real(self) -> Any:
        """Настоящая сессия, создаваемая один раз на процесс."""
        if Lazy._session is None:
            import warnings  # noqa: PLC0415 — заглушить чужое предупреждение

            from pyspark.sql import SparkSession  # noqa: PLC0415 — только в образе с JVM

            # PySpark ворчит на свежую pandas при каждом обращении к
            # преобразованиям. Читателю это сообщение ничего не говорит и
            # ничего от него не требует — он не выбирал версий.
            warnings.filterwarnings("ignore", category=FutureWarning, module="pyspark.*")

            Lazy._session = (
                SparkSession.builder.master("local[1]")
                .appName("лаборатория")
                # Веб-интерфейс Spark некуда показывать: сети у контейнера нет,
                # а порт он занимает и память под него тратит.
                .config("spark.ui.enabled", "false")
                .config("spark.driver.memory", "768m")
                .config("spark.driver.host", "127.0.0.1")
                # Промежуточные файлы — во временную файловую систему сессии:
                # другого места записи у песочницы нет.
                .config("spark.local.dir", _HOME)
                # То же самое для самой JVM. Без этого Spark пытается писать в
                # `/tmp`, который в песочнице открыт только на чтение, и
                # виртуальная машина умирает раньше, чем сообщит свой порт, —
                # именно так выглядел «Java gateway process exited».
                .config("spark.driver.extraJavaOptions", f"-Djava.io.tmpdir={_HOME}")
                # Учебные наборы маленькие: двести партиций на них означали бы
                # двести пустых задач на каждый группировочный запрос.
                .config("spark.sql.shuffle.partitions", "4")
                .getOrCreate()
            )
            Lazy._session.sparkContext.setLogLevel("ERROR")
        return Lazy._session

    def __getattr__(self, name: str) -> Any:
        """Любое обращение к `spark` поднимает сессию и уходит в неё."""
        return getattr(self._real(), name)

    def __repr__(self) -> str:
        """Показывается как сессия, если она уже есть, и как обещание, если нет."""
        if Lazy._session is None:
            return "<SparkSession: поднимется при первом обращении>"
        return repr(Lazy._session)
