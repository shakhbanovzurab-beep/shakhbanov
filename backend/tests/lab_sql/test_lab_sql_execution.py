"""Учебный PostgreSQL: выполнение, обрезка выдачи, время, наборы данных и отмена."""

import asyncio

import pytest

from app.features.lab.execution.base import DATASET_UNAVAILABLE_ENAME, MAX_OUTPUT_ROWS
from app.features.lab.execution.sql import PostgresLabRunner
from app.features.lab.schemas import ExecuteRequest
from app.features.lab.service import LabService
from tests.lab_sql.sql_runs import SHOWCASE_QUERY, error_of, run, table_of


async def test_showcase_exercise_returns_the_expected_actors(runner: PostgresLabRunner) -> None:
    """Эталон задания витрины даёт непустой ответ на учебных данных."""
    result = await run(runner, SHOWCASE_QUERY)

    table = table_of(result)
    assert result.status == "success"
    assert [column.name for column in table.columns] == ["first_name", "last_name", "rentals"]
    assert len(table.rows) == 5
    assert table.rows[0][2] > 0


async def test_column_types_come_from_the_cursor(runner: PostgresLabRunner) -> None:
    """Тип колонки берётся у сервера, а не угадывается по значению."""
    result = await run(runner, "SELECT film_id, title, rental_rate, NULL::date AS d FROM film")

    assert [column.type for column in table_of(result).columns] == [
        "int4",
        "text",
        "numeric",
        "date",
    ]


async def test_numbers_stay_numbers(runner: PostgresLabRunner) -> None:
    """`numeric` уходит числом: проверка решений сверяет числа с допуском."""
    result = await run(runner, "SELECT rental_rate FROM film ORDER BY film_id LIMIT 1")

    assert table_of(result).rows[0][0] == pytest.approx(3.99)


async def test_dates_become_iso_strings(runner: PostgresLabRunner) -> None:
    result = await run(runner, "SELECT rental_date FROM rental ORDER BY rental_id LIMIT 1")

    value = table_of(result).rows[0][0]
    assert isinstance(value, str)
    assert value.count("-") == 2


async def test_null_stays_null(runner: PostgresLabRunner) -> None:
    """NULL рисуется как NULL, а не как пустая строка."""
    result = await run(runner, "SELECT return_date FROM rental WHERE return_date IS NULL LIMIT 1")

    assert table_of(result).rows[0][0] is None


# --- Обрезка выдачи ------------------------------------------------------


async def test_large_result_is_truncated(runner: PostgresLabRunner) -> None:
    """Учебный запрос без LIMIT легко возвращает миллионы строк."""
    result = await run(runner, "SELECT g FROM generate_series(1, 5000) AS g")

    table = table_of(result)
    assert table.truncated
    assert len(table.rows) == MAX_OUTPUT_ROWS


async def test_truncated_table_knows_the_real_total(runner: PostgresLabRunner) -> None:
    """Панель пишет «показано N из M» — без настоящего M строка вводит в заблуждение."""
    result = await run(runner, "SELECT g FROM generate_series(1, 5000) AS g")

    assert table_of(result).total_rows == 5000


async def test_total_survives_a_trailing_comment(runner: PostgresLabRunner) -> None:
    """Подсчёт оборачивает запрос: без переноса строки комментарий съел бы скобку."""
    result = await run(runner, "SELECT g FROM generate_series(1, 5000) AS g -- всё")

    assert table_of(result).total_rows == 5000


async def test_short_result_is_not_truncated(runner: PostgresLabRunner) -> None:
    result = await run(runner, "SELECT country FROM country")

    table = table_of(result)
    assert not table.truncated
    assert table.total_rows == len(table.rows)


async def test_slow_query_is_stopped(runner: PostgresLabRunner) -> None:
    """Таймаут ставится снаружи запроса и приезжает своим статусом."""
    result = await run(runner, "SELECT pg_sleep(5)", timeout_ms=700)

    assert result.status == "timeout"
    assert "57014" in error_of(result).traceback[0]


async def test_requested_budget_is_capped_by_the_stand(runner: PostgresLabRunner) -> None:
    """Час, запрошенный клиентом, подрезается потолком SQL в десять секунд."""
    service = LabService({"sql": runner, "python": runner, "pyspark": runner})

    result = await service.execute(
        ExecuteRequest(
            language="sql",
            code="SELECT pg_sleep(30)",
            dataset_id="dvdrental",
            timeout_ms=60 * 60 * 1000,
        ),
    )

    assert result.status == "timeout"


# --- Наборы данных -------------------------------------------------------


async def test_dataset_without_a_database_is_refused(runner: PostgresLabRunner) -> None:
    """Объявленный, но не поднятый набор отвечает тем же, чем отвечал мок."""
    result = await run(runner, "SELECT 1", dataset="northwind")

    assert error_of(result).ename == DATASET_UNAVAILABLE_ENAME


async def test_query_without_a_dataset_is_refused(runner: PostgresLabRunner) -> None:
    result = await run(runner, "SELECT 1", dataset=None)

    assert error_of(result).ename == DATASET_UNAVAILABLE_ENAME


async def test_pagila_is_the_same_set_under_another_name(runner: PostgresLabRunner) -> None:
    """Задание, написанное под кинопрокат, работает и на Pagila."""
    result = await run(runner, SHOWCASE_QUERY, dataset="pagila")

    assert result.status == "success"
    assert len(table_of(result).rows) == 5


async def test_cancelled_request_stops_the_query(runner: PostgresLabRunner) -> None:
    """Оборванное соединение обязано останавливать вычисление.

    Иначе запрос читателя, закрывшего вкладку, продолжает занимать сервер до
    собственного таймаута — а таких вкладок закрывают много.
    """
    task = asyncio.create_task(run(runner, "SELECT pg_sleep(20)", timeout_ms=20_000))
    await asyncio.sleep(0.5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    # Сервер больше не считает: свободное соединение отдаёт ответ сразу.
    result = await run(runner, "SELECT 1", timeout_ms=2000)
    assert result.status == "success"
