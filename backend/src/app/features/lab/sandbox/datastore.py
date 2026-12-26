"""Данные учебной среды со стороны ядра: обзор наборов и обмен результатами.

Сосед `worker.py` по каталогу, а не пакет приложения: ядро не импортирует
`app` ни одной строкой, и это правило здесь не нарушается.

У песочницы нет ни сети, ни учётных данных к базе — и не будет: это граница
изоляции, а не недоделка. Поэтому данные приезжают к ней, а не она за ними.
Путей ровно два, и оба идут через файловую систему:

  - результат `%%sql` приходит потоком Arrow по каналу заданий и становится
    переменной сессии;
  - `lab.put` и `lab.get` пишут и читают общий каталог читателя. Он один на
    человека, а не на песочницу, — только так результат из ноутбука Python
    доступен в ноутбуке PySpark: это два разных контейнера. Соседний читатель
    этого каталога не видит, ему его никто не монтировал.

Каталог наборов кладёт туда же брокер: `lab.datasets()` и `lab.schema()`
читают его из файла, потому что спросить им некого.
"""

import contextlib
import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

# Точка монтирования общего каталога. Берётся из окружения по той же причине,
# что и домашний каталог сессии: в песочнице это всегда одно и то же место, а
# в тестах ядро запускается без контейнера, и писать ему туда нечем.
SHARED_DIR: Final = os.environ.get("LAB_SHARED_DIR", "/run/lab-data")
CATALOG_FILE: Final = "catalog.json"
# Длина имени результата. Оно же имя файла: длиннее пределов файловой
# системы имя быть не может, а короче шестидесяти четырёх символов бывает
# любое осмысленное.
NAME_LIMIT: Final = 64
# Потолок на строки в одном датафрейме. Дублирует `MATERIALIZE_MAX_ROWS` из
# `limits.py`: ядро не импортирует приложение, а предел нужен и здесь — чтобы
# `lab.put` не выложил на общий том больше, чем поместится обратно в память.
MAX_FRAME_ROWS: Final = 200_000


# Как развернуть таблицу Arrow в датафрейм. Ставит ядро: про Spark знает оно,
# а хранилищу знать незачем — оно про файлы и каталог.
# Сессия Spark, если этой песочнице она положена. Ставит ядро: про JVM знает
# оно, а хранилищу знать незачем — оно про файлы и каталог.
_spark: Callable[[], Any] | None = None


def install(spark: Callable[[], Any] | None) -> None:
    """Говорит хранилищу, есть ли в этой песочнице Spark."""
    global _spark  # noqa: PLW0603 — сессия одна на процесс, как и ядро
    _spark = spark


def _frame(table: Any) -> Any:
    """Таблицу Arrow — в датафрейм того языка, в котором её будут считать.

    В песочнице с JVM читатель ждёт датафрейм Spark: `%%sql` и `lab.get`
    должны давать то, с чем работают остальные ячейки, а не pandas, у которого
    другой API.
    """
    frame = table.to_pandas()
    return frame if _spark is None else _spark().createDataFrame(frame)


def read(payload: bytes) -> Any:
    """Разворачивает поток Arrow в датафрейм: так он приезжает из API."""
    return _frame(_arrow().ipc.open_stream(payload).read_all())


def checked_name(name: str) -> str:
    """Проверяет имя результата: это и переменная, и файл.

    Правило — правило Python для имён: `выручка` и `rfm` подходят, `../побег`
    и `имя с пробелом` нет. Оно же закрывает выход из каталога: в имени
    Python не бывает ни косой черты, ни точки, ни нулевого байта.

    Латиницей ограничивать нельзя: половина учебных ячеек написана
    по-русски, и `lab.put("чек", df)` — это обычная строка урока.
    """
    if not name.isidentifier() or len(name) > NAME_LIMIT:
        message = (
            f"имя «{name}» не подходит: нужно имя переменной Python "
            f"не длиннее {NAME_LIMIT} символов"
        )
        raise ValueError(message)
    return name


def _arrow() -> Any:
    """Модуль Arrow. Импорт отложен: он нужен не каждой ячейке."""
    import pyarrow as pa  # noqa: PLC0415 — платить импортом за каждую сессию незачем

    return pa


def to_arrow(value: Any) -> Any:
    """Датафрейм любого из двух языков — в таблицу Arrow."""
    pa = _arrow()
    frame = value.toPandas() if hasattr(value, "toPandas") else value
    if hasattr(frame, "to_dict"):
        table = pa.Table.from_pandas(frame, preserve_index=False)
    else:
        message = "положить можно датафрейм pandas или PySpark"
        raise TypeError(message)
    if table.num_rows > MAX_FRAME_ROWS:
        message = (
            f"строк {table.num_rows}, а предел {MAX_FRAME_ROWS}: "
            "сократите выборку — обрезать её молча значило бы отдать неверные числа"
        )
        raise ValueError(message)
    return table


class Lab:
    """Данные учебной среды из ячейки: обзор, обмен между языками.

    Живёт в области видимости под именем `lab`. Ходит не по сети — её нет, —
    а по файлам общего каталога читателя и по каталогу наборов, который
    брокер положил туда же при создании песочницы.
    """

    def datasets(self) -> list[dict[str, Any]]:
        """Наборы данных стенда — те же, что показывает витрина."""
        catalog = self._catalog()
        listed = catalog.get("datasets", [])
        return list(listed) if isinstance(listed, list) else []

    def schema(self, dataset_id: str) -> dict[str, Any]:
        """Состав набора: таблицы, колонки, типы, оговорки."""
        schemas = self._catalog().get("schemas", {})
        found = schemas.get(dataset_id) if isinstance(schemas, dict) else None
        if found is None:
            listed = ", ".join(str(item.get("id", "")) for item in self.datasets())
            known = listed or "нет ни одного"
            message = f"набора «{dataset_id}» на стенде нет; есть: {known}"
            raise KeyError(message)
        return dict(found)

    def put(self, name: str, value: Any) -> str:
        """Кладёт датафрейм под именем — для сессии на другом языке."""
        path = self._path(checked_name(name))
        table = to_arrow(value)
        pa = _arrow()
        # Пишем во временный файл рядом и переименовываем: сессия на другом
        # языке может читать этот же каталог прямо сейчас, и наткнуться на
        # половину файла она не должна.
        staging = path.with_name(f"{path.name}.{os.getpid()}")
        with (
            pa.OSFile(str(staging), "wb") as sink,
            pa.ipc.new_stream(sink, table.schema) as writer,
        ):
            writer.write_table(table)
        staging.replace(path)
        return name

    def get(self, name: str) -> Any:
        """Возвращает то, что положили под этим именем."""
        path = self._path(checked_name(name))
        pa = _arrow()
        try:
            with pa.OSFile(str(path), "rb") as source:
                table = pa.ipc.open_stream(source).read_all()
        except FileNotFoundError:
            known = ", ".join(self.names()) or "ничего не положено"
            message = f"«{name}» не найдено; есть: {known}"
            raise KeyError(message) from None
        return _frame(table)

    def names(self) -> list[str]:
        """Имена всего, что лежит в общем каталоге читателя."""
        try:
            found = list(Path(SHARED_DIR).iterdir())
        except OSError:
            return []
        return sorted(item.stem for item in found if item.suffix == ".arrow")

    def drop(self, name: str) -> None:
        """Убирает результат: место на общем томе не бесконечно."""
        with contextlib.suppress(OSError):
            self._path(checked_name(name)).unlink(missing_ok=True)

    @staticmethod
    def _path(name: str) -> Path:
        """Путь к файлу результата. Имя уже проверено."""
        return Path(SHARED_DIR) / f"{name}.arrow"

    @staticmethod
    def _catalog() -> dict[str, Any]:
        """Каталог наборов, положенный брокером при создании песочницы."""
        try:
            loaded = json.loads((Path(SHARED_DIR) / CATALOG_FILE).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return loaded if isinstance(loaded, dict) else {}
