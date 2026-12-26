"""Учебный PostgreSQL: материализация — SQL в датафрейм."""

import pyarrow as pa

from app.features.lab import frames
from app.features.lab.execution.base import DATASET_UNAVAILABLE_ENAME
from app.features.lab.execution.sql import PostgresLabRunner
from app.features.lab.limits import MATERIALIZE_MAX_ROWS
from app.features.lab.outputs import ErrorOutput
from tests.lab_sql.sql_runs import run, table_of


async def test_materialized_rows_match_the_query(runner: PostgresLabRunner) -> None:
    """Перенос обязан давать ровно то же, что запрос показывает на экране.

    Сверяется не число строк, а сами значения: обрезанная или переставленная
    выдача выглядела бы правдоподобно, и заметить подмену было бы нечем.
    """
    query = "SELECT customer_id, first_name, last_name FROM customer ORDER BY customer_id"

    shown = table_of(await run(runner, query))
    fetched = await runner.fetch("dvdrental", query, MATERIALIZE_MAX_ROWS, 10_000)

    assert fetched.error is None
    assert not fetched.overflow
    assert fetched.columns == [column.name for column in shown.columns]
    assert [list(row) for row in fetched.rows] == [list(row) for row in shown.rows]
    assert len(fetched.rows) == shown.total_rows


async def test_materialized_types_survive_the_wire(runner: PostgresLabRunner) -> None:
    """Дата, приехавшая строкой, в ноутбуке остаётся строкой.

    И первый же график по времени рисуется в алфавитном порядке. Поэтому на
    проводе типы свои: Arrow, а не JSON.
    """
    fetched = await runner.fetch(
        "dvdrental",
        "SELECT rental_id, rental_date, amount FROM rental ORDER BY rental_id LIMIT 5",
        MATERIALIZE_MAX_ROWS,
        10_000,
    )
    table = pa.ipc.open_stream(frames.encode(fetched.columns, fetched.rows)).read_all()

    assert fetched.error is None
    kinds = dict(zip(table.schema.names, (str(field.type) for field in table.schema), strict=True))
    assert kinds["rental_id"] == "int64"
    assert kinds["rental_date"] == "date32[day]"
    # `numeric` приезжает Decimal и уходит double: точность десятичного типа
    # не переживает дорогу до pandas, а учебная сумма в double помещается.
    assert kinds["amount"] == "double"


async def test_too_many_rows_is_a_refusal_not_a_trim(runner: PostgresLabRunner) -> None:
    """Обрезанный датафрейм даёт неверные числа, и читатель этого не заметит."""
    fetched = await runner.fetch("dvdrental", "SELECT * FROM rental", 10, 10_000)

    assert fetched.overflow
    assert fetched.rows == []


async def test_materialize_refuses_a_dataset_that_is_not_loaded(
    runner: PostgresLabRunner,
) -> None:
    """Набора нет — отказ с именем, а не пустая выдача."""
    fetched = await runner.fetch("nosuch", "SELECT 1", MATERIALIZE_MAX_ROWS, 10_000)

    assert fetched.error is not None
    assert fetched.error.ename == DATASET_UNAVAILABLE_ENAME


async def test_write_attempt_explains_the_read_only_rule(runner: PostgresLabRunner) -> None:
    """Отказ базы читателю ничего не объясняет: объясняем сами.

    Поток «Python → SQL» закрыт правами роли, и это не временное состояние.
    Значит, читателю нужно сказать, куда класть результат расчёта, — иначе он
    будет искать способ обойти отказ.
    """
    failed = await run(runner, "INSERT INTO country (country_id, country) VALUES (99, 'X')")

    error = failed.outputs[0]
    assert isinstance(error, ErrorOutput)
    assert any("только на чтение" in line for line in error.traceback)
    assert any("lab.put" in line for line in error.traceback)
