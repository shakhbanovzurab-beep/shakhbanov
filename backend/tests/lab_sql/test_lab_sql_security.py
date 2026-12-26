"""Учебный PostgreSQL: каждая попытка записи заканчивается отказом.

Набор о безопасности здесь главный. Читатель присылает произвольный SQL, и
единственная причина, по которой это допустимо, — отсутствие прав, а не
разбор текста запроса. Каждая попытка записи проверяется отдельно и обязана
закончиться отказом.
"""

import asyncpg
import pytest

from app.features.lab.execution.sql import PostgresLabRunner
from tests.lab_sql.sql_runs import WRITES, error_of, run, table_of


@pytest.mark.parametrize(("query", "label"), WRITES, ids=[label for _, label in WRITES])
async def test_write_attempts_are_refused(
    runner: PostgresLabRunner,
    query: str,
    label: str,
) -> None:
    """Ни одна попытка записи не проходит."""
    result = await run(runner, query)

    assert result.status == "error", label
    assert error_of(result).ename != "None"


async def test_second_statement_is_refused(runner: PostgresLabRunner) -> None:
    """Расширенный протокол не принимает две команды в одном запросе."""
    result = await run(runner, "SELECT 1; DROP TABLE rental;")

    assert result.status == "error"
    assert "multiple commands" in error_of(result).evalue


async def test_copy_from_program_is_refused(runner: PostgresLabRunner) -> None:
    """`COPY ... FROM PROGRAM` — выполнение команд на контейнере базы."""
    result = await run(runner, "COPY country TO PROGRAM 'id'")

    assert result.status == "error"


async def test_server_files_are_not_readable(runner: PostgresLabRunner) -> None:
    result = await run(runner, "SELECT pg_read_file('/etc/passwd')")

    assert result.status == "error"


async def test_password_hashes_are_not_readable(runner: PostgresLabRunner) -> None:
    result = await run(runner, "SELECT * FROM pg_shadow")

    assert result.status == "error"


async def test_grants_hold_without_the_read_only_setting(lab_dsn: str) -> None:
    """Главная проверка набора.

    `default_transaction_read_only` — обычный параметр сессии, и читатель,
    дотянувшийся до соединения, вправе выключить его себе сам. Значит защитой
    он быть не может: держать обязаны гранты. Здесь параметр снимается
    намеренно, и каждая попытка записи всё равно упирается в отсутствие права.
    """
    connection = await asyncpg.connect(lab_dsn, database="dvdrental")
    try:
        await connection.execute("SET default_transaction_read_only = off")
        assert await connection.fetchval("SHOW default_transaction_read_only") == "off"

        refusals = []
        for query, label in WRITES:
            try:
                await connection.execute(query)
            except asyncpg.PostgresError as exc:
                refusals.append((label, exc.sqlstate))
            else:  # pragma: no cover — сюда попадаем только при дыре в правах
                pytest.fail(f"запись прошла: {label}")

        assert len(refusals) == len(WRITES)
        # Все отказы — по правам или по владению, а не по режиму транзакции.
        assert {state for _, state in refusals} <= {"42501", "42P01"}
        assert await connection.fetchval("SELECT count(*) FROM rental") == 520
    finally:
        await connection.close()


async def test_self_grant_confers_nothing(lab_dsn: str) -> None:
    """Выдача прав себе — не ошибка, а пустое действие.

    PostgreSQL отвечает на `GRANT` от невладельца успехом и предупреждением
    «no privileges were granted»: команда проходит, прав не прибавляется.
    Проверять здесь нужно не код ответа, а сами права — иначе тест на
    «успешный GRANT» выглядел бы как дыра, которой нет.
    """
    connection = await asyncpg.connect(lab_dsn, database="dvdrental")
    try:
        await connection.execute("SET default_transaction_read_only = off")
        await connection.execute("GRANT ALL ON ALL TABLES IN SCHEMA public TO lab_reader")

        granted = await connection.fetchval(
            "SELECT has_table_privilege('lab_reader', 'film', 'INSERT')",
        )
        assert granted is False
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await connection.execute("UPDATE film SET title = 'x'")
    finally:
        await connection.close()


async def test_data_survives_every_attempt(runner: PostgresLabRunner) -> None:
    """После всех попыток строки на месте."""
    for query, _ in WRITES:
        await run(runner, query)

    result = await run(runner, "SELECT count(*) FROM rental")

    assert table_of(result).rows[0][0] == 520
