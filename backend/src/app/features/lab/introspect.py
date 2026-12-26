"""Слой знаний о данных: схема учебного набора из самой базы.

`DatasetSchema` — не документация, а то, чем пользуется агент: по нему Leo
собирает JOIN и объясняет читателю, что где лежит. Поэтому состав таблиц
читается из `information_schema` и `pg_catalog`, а не описывается руками —
описание руками расходится с базой в первый же день.

Назначение таблицы и роль колонки живут там же, в COMMENT: они приезжают
вместе с данными (`deploy/sql/lab/10-cinema.sql`) и не требуют отдельной
таблицы аннотаций. Примеры строк берутся настоящие: выдуманные хуже
отсутствующих, потому что по ним агент делает выводы о содержимом.

Схема меняется только при обновлении набора, поэтому она кэшируется в Redis.
Обход каталога стоит десятка запросов, а панель обзора данных открывается
рядом с каждым заданием на странице.
"""

from typing import Final

import asyncpg
from redis.asyncio import Redis

from app.core import cache
from app.core.config import settings
from app.core.logging import get_logger
from app.features.lab.dataset_schemas import (
    ColumnSchema,
    DatasetSchema,
    DatasetSummary,
    RelationSchema,
    TableSchema,
)
from app.features.lab.execution.base import to_cell
from app.features.lab.outputs import CellValue

log = get_logger(__name__)

CACHE_PREFIX: Final = "lab:schema:"
# Сколько строк-примеров показывать. Три достаточно, чтобы понять содержимое
# колонки, и мало настолько, чтобы не пересказывать таблицу целиком.
SAMPLE_ROWS: Final = 3

_TABLES: Final = """
SELECT c.relname AS name,
       n.nspname AS schema_name,
       COALESCE(obj_description(c.oid, 'pg_class'), '') AS note,
       GREATEST(c.reltuples, 0)::bigint AS approx_rows
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind IN ('r', 'p', 'v', 'm')
  AND n.nspname = 'public'
ORDER BY c.relname
"""

_COLUMNS: Final = """
SELECT c.relname AS table_name,
       a.attname AS name,
       format_type(a.atttypid, a.atttypmod) AS type,
       NOT a.attnotnull AS nullable,
       COALESCE(col_description(c.oid, a.attnum), '') AS note
FROM pg_attribute a
JOIN pg_class c ON c.oid = a.attrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public'
  AND c.relkind IN ('r', 'p', 'v', 'm')
  AND a.attnum > 0
  AND NOT a.attisdropped
ORDER BY c.relname, a.attnum
"""

# Ключи и внешние ссылки берутся из pg_constraint: там они лежат массивами
# номеров колонок, и разворачивать их приходится соединением с pg_attribute.
#
# `contype` приводится к тексту намеренно: это внутренний тип `"char"`, и
# asyncpg отдаёт его байтами. Сравнение с 'p' на стороне Python молча не
# срабатывало, и ни один первичный ключ не был отмечен.
_KEYS: Final = """
SELECT con.contype::text AS kind,
       child.relname AS table_name,
       child_column.attname AS column_name,
       parent.relname AS parent_table,
       parent_column.attname AS parent_column
FROM pg_constraint con
JOIN pg_class child ON child.oid = con.conrelid
JOIN pg_namespace n ON n.oid = child.relnamespace
JOIN LATERAL unnest(con.conkey) WITH ORDINALITY AS k(attnum, ord) ON TRUE
JOIN pg_attribute child_column
  ON child_column.attrelid = con.conrelid AND child_column.attnum = k.attnum
LEFT JOIN pg_class parent ON parent.oid = con.confrelid
LEFT JOIN LATERAL unnest(con.confkey) WITH ORDINALITY AS f(attnum, ord)
  ON f.ord = k.ord
LEFT JOIN pg_attribute parent_column
  ON parent_column.attrelid = con.confrelid AND parent_column.attnum = f.attnum
WHERE n.nspname = 'public' AND con.contype IN ('p', 'f')
ORDER BY child.relname, k.ord
"""


async def _sample(
    connection: asyncpg.Connection,
    table: str,
) -> list[dict[str, CellValue]]:
    """Несколько настоящих строк таблицы.

    Имя таблицы приходит из каталога самой базы, а не от читателя, и потому
    подставляется в текст запроса: идентификатор параметром не передать.
    Экранирование здесь — ровно то, что делает `quote_ident`: удвоение
    внутренней кавычки и обрамление внешними. Без него таблица с именем из
    ключевого слова или с кавычкой внутри сломала бы обход каталога.
    """
    quoted = table.replace('"', '""')
    rows = await connection.fetch(f'SELECT * FROM public."{quoted}" LIMIT {SAMPLE_ROWS}')  # noqa: S608  # nosec B608
    return [{key: to_cell(value) for key, value in row.items()} for row in rows]


async def read_schema(
    connection: asyncpg.Connection,
    summary: DatasetSummary,
    caveats: list[str],
) -> DatasetSchema:
    """Собирает описание набора из каталога PostgreSQL."""
    tables = await connection.fetch(_TABLES)
    columns = await connection.fetch(_COLUMNS)
    keys = await connection.fetch(_KEYS)

    primary: set[tuple[str, str]] = set()
    foreign: dict[tuple[str, str], tuple[str, str]] = {}
    for key in keys:
        place = (key["table_name"], key["column_name"])
        if key["kind"] == "p":
            primary.add(place)
        elif key["parent_table"] is not None:
            foreign[place] = (key["parent_table"], key["parent_column"])

    by_table: dict[str, list[ColumnSchema]] = {}
    for column in columns:
        place = (column["table_name"], column["name"])
        reference = foreign.get(place)
        by_table.setdefault(column["table_name"], []).append(
            ColumnSchema(
                name=column["name"],
                type=column["type"],
                nullable=column["nullable"],
                note=column["note"] or None,
                primary_key=place in primary,
                references=f"{reference[0]}.{reference[1]}" if reference else None,
            ),
        )

    described = [
        TableSchema(
            name=table["name"],
            schema_name=table["schema_name"],
            note=table["note"],
            columns=by_table.get(table["name"], []),
            approx_rows=table["approx_rows"],
            sample=await _sample(connection, table["name"]),
        )
        for table in tables
    ]

    relations = [
        RelationSchema(
            from_table=table,
            to=parent,
            on=f"{table}.{column} = {parent}.{parent_column}",
            # Внешний ключ всегда смотрит со стороны «многих» на сторону
            # «одного»: у ссылки в дочерней таблице другой стороны не бывает.
            kind="many-to-one",
        )
        for (table, column), (parent, parent_column) in sorted(foreign.items())
    ]

    return DatasetSchema(
        **summary.model_dump(),
        tables=described,
        relations=relations,
        caveats=caveats,
    )


async def cached_schema(
    connection: asyncpg.Connection,
    summary: DatasetSummary,
    caveats: list[str],
    redis: Redis | None = None,
) -> DatasetSchema:
    """То же, но через Redis: обход каталога стоит десятка запросов."""
    store = redis if redis is not None else cache.client()
    key = f"{CACHE_PREFIX}{summary.id}"
    try:
        stored = await store.get(key)
    except Exception as exc:  # noqa: BLE001 — просевший кэш не повод не ответить
        log.warning("lab_schema_cache_unavailable", error=type(exc).__name__)
        stored = None

    if stored:
        return DatasetSchema.model_validate_json(stored)

    schema = await read_schema(connection, summary, caveats)
    try:
        # В кэше лежит внутреннее представление, а не то, что уходит на
        # провод: псевдонимы `schema` и `from` заданы только на сериализацию,
        # и прочитать их обратно теми же именами модель не умеет.
        await store.set(
            key,
            schema.model_dump_json(),
            ex=settings.lab_schema_cache_ttl_seconds,
        )
    except Exception as exc:  # noqa: BLE001 — просевший кэш не повод не ответить
        log.warning("lab_schema_cache_write_failed", error=type(exc).__name__)
    return schema
