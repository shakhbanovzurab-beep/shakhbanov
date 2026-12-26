"""Датафрейм на проводе между API и песочницей.

Запрос исполняет API — у него есть база; работать с результатом читатель
хочет в песочнице — у неё есть pandas и Spark. Между ними один канал: unix-
сокет брокера. Здесь — то, что по нему едет.

Формат — поток Arrow IPC, не parquet. Разница не в размере: у обоих внутри
одни и те же колонки, и на учебных объёмах экономия parquet теряется на фоне
одного сокета. Разница в цене на концах. Arrow IPC пишется и читается без
сжатия и без футера, то есть без второго прохода по данным, и на стороне
песочницы разворачивается в pandas без копии. Parquet выиграл бы, если бы
результат ложился на диск и жил там — но он не ложится: путь у него от базы до
переменной сессии, и второй раз его никто не читает.

Типы едут типами. Дата, приехавшая строкой, в ноутбуке становится строкой — и
первый же график по времени рисуется в алфавитном порядке. Поэтому здесь не
переиспользуется `to_cell` из контракта вывода: там значения готовятся для
JSON и таблицы на экране, здесь — для расчёта.
"""

from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Final

import pyarrow as pa

# Что Arrow принимает без перевода. Всё остальное — идентификаторы,
# диапазоны, массивы, JSON — приезжает строкой: показать такое читателю
# честнее, чем не отдать колонку вовсе.
_NATIVE: Final = (bool, int, float, str, bytes, date, datetime, time, timedelta)


def _value(cell: object) -> object:
    """Приводит значение из базы к тому, что понимает Arrow.

    `numeric` в PostgreSQL — это `Decimal`, и Arrow умеет хранить его точно.
    Но точность десятичного типа не переживает дорогу до pandas: там он
    становится колонкой объектов, по которой не считается ни среднее, ни
    график. Учебная сумма выручки в double помещается без потерь, и выбор
    сделан в пользу колонки, с которой можно работать.
    """
    if cell is None or isinstance(cell, _NATIVE):
        return cell
    if isinstance(cell, Decimal):
        return float(cell)
    return str(cell)


def encode(columns: Sequence[str], rows: Sequence[Sequence[object]]) -> bytes:
    """Собирает поток Arrow IPC из строк, как их вернул PostgreSQL.

    Колонка собирается целиком, а не по строкам: Arrow хранит данные по
    колонкам, и построчная сборка означала бы транспонирование дважды.
    """
    arrays = []
    for index, name in enumerate(columns):
        values = [_value(row[index]) for row in rows]
        try:
            arrays.append(pa.array(values))
        except (pa.ArrowInvalid, pa.ArrowTypeError, pa.ArrowNotImplementedError):
            # Смешанная колонка: в одной приехали и число, и строка. Такое
            # даёт `CASE`, `coalesce` и `json_build_object`. Строкой она
            # доедет вся целиком и останется читаемой.
            arrays.append(pa.array([None if item is None else str(item) for item in values]))
        del name

    table = pa.Table.from_arrays(arrays, names=list(columns))
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, table.schema) as writer:
        writer.write_table(table)
    return bytes(sink.getvalue())
