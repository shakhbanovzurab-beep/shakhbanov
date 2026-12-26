"""Учебный PostgreSQL: личные копии — где читателю можно писать."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import asyncpg
import pytest
from testcontainers.community.postgres import PostgresContainer

from app.features.lab.execution.sql import PostgresLabRunner
from app.features.lab.limits import WORKSPACE_TTL_HOURS
from app.features.lab.schemas import ExecuteRequest
from app.features.lab.workspaces import Workspaces
from tests.lab_sql.conftest import AUTHOR_PASSWORD, KEEPER_PASSWORD, READONLY_PASSWORD
from tests.lab_sql.sql_runs import run, table_of


def _psql(cluster: PostgresContainer, *args: str) -> None:
    """Выполняет psql внутри кластера — тем же, чем это делает стенд."""
    code, output = cluster.exec(["psql", "-v", "ON_ERROR_STOP=1", "-U", "postgres", *args])
    assert code == 0, output.decode(errors="replace")


@pytest.fixture
async def writable(
    lab_cluster: PostgresContainer,
    lab_dsn: str,
) -> AsyncIterator[PostgresLabRunner]:
    """Исполнитель, умеющий заводить читателю личную копию набора.

    Роли и шаблон поднимаются теми же файлами и тем же psql, что уезжают на
    стенд: проверять права, переписанные для теста, значило бы проверять не
    то, что развёрнуто.
    """
    admin = lab_dsn.replace(f"lab_reader:{READONLY_PASSWORD}", "postgres:postgres")
    _psql(
        lab_cluster,
        "-d",
        "postgres",
        "-v",
        f"author_password={AUTHOR_PASSWORD}",
        "-v",
        f"keeper_password={KEEPER_PASSWORD}",
        "-f",
        "/docker-entrypoint-initdb.d/sql/30-workspace.sql",
    )
    _psql(
        lab_cluster,
        "-d",
        "postgres",
        "-v",
        "db=dvdrental",
        "-v",
        "template=dvdrental__tpl",
        "-f",
        "/docker-entrypoint-initdb.d/sql/40-template.sql",
    )
    built = PostgresLabRunner(
        lab_dsn,
        admin.replace("postgres:postgres", f"lab_author:{AUTHOR_PASSWORD}"),
        Workspaces(admin.replace("postgres:postgres", f"lab_keeper:{KEEPER_PASSWORD}")),
    )
    try:
        yield built
    finally:
        await built.close()
        await _drop_workspaces(admin)


async def _drop_workspaces(admin_dsn: str) -> None:
    """Убирает копии, оставшиеся от теста."""
    connection = await asyncpg.connect(admin_dsn)
    try:
        for name in await connection.fetch(
            "SELECT datname FROM pg_database WHERE datname LIKE 'lab__%'",
        ):
            await connection.execute(f'DROP DATABASE "{name["datname"]}" WITH (FORCE)')
    finally:
        await connection.close()


async def test_write_forks_the_dataset_for_this_reader(writable: PostgresLabRunner) -> None:
    """Учиться на `INSERT` надо на настоящей базе, а не на её описании."""
    before = table_of(await run(writable, "SELECT count(*) AS c FROM country"))
    written = await writable.run(
        ExecuteRequest(
            language="sql",
            code="INSERT INTO country (country_id, country) VALUES (999, 'Лабландия')",
            dataset_id="dvdrental",
        ),
        "a:первый",
    )
    after = table_of(
        await writable.run(
            ExecuteRequest(
                language="sql",
                code="SELECT count(*) AS c FROM country",
                dataset_id="dvdrental",
            ),
            "a:первый",
        ),
    )

    assert written.status == "success"
    assert after.rows[0][0] == int(str(before.rows[0][0])) + 1


async def test_neighbour_does_not_see_the_copy(writable: PostgresLabRunner) -> None:
    """Копия на то и личная: сосед продолжает видеть общий набор."""
    await writable.run(
        ExecuteRequest(
            language="sql",
            code="INSERT INTO country (country_id, country) VALUES (998, 'Соседия')",
            dataset_id="dvdrental",
        ),
        "a:первый",
    )
    theirs = table_of(
        await writable.run(
            ExecuteRequest(
                language="sql",
                code="SELECT count(*) AS c FROM country WHERE country_id = 998",
                dataset_id="dvdrental",
            ),
            "a:второй",
        ),
    )

    assert theirs.rows[0][0] == 0


async def test_reset_returns_the_shared_dataset(writable: PostgresLabRunner) -> None:
    """Вернуть исходное читатель должен уметь сам, не дожидаясь суток."""
    await writable.run(
        ExecuteRequest(
            language="sql",
            code="DROP TABLE film_actor",
            dataset_id="dvdrental",
        ),
        "a:первый",
    )
    dropped = await writable.reset("dvdrental", "a:первый")
    restored = table_of(
        await writable.run(
            ExecuteRequest(
                language="sql",
                code="SELECT count(*) AS c FROM film_actor",
                dataset_id="dvdrental",
            ),
            "a:первый",
        ),
    )

    assert dropped
    assert int(str(restored.rows[0][0])) > 0


async def test_expired_copies_are_swept(writable: PostgresLabRunner, lab_dsn: str) -> None:
    """Копия живёт сутки. Возраст читается из самой базы, а не из памяти.

    Отметку ставит создание, и подделать её в тесте — единственный способ
    прожить сутки за секунду.
    """
    keeper = lab_dsn.replace(f"lab_reader:{READONLY_PASSWORD}", f"lab_keeper:{KEEPER_PASSWORD}")
    workspaces = Workspaces(keeper)
    name = await workspaces.ensure("dvdrental", "a:первый")

    connection = await asyncpg.connect(keeper)
    try:
        old = datetime.now(UTC) - timedelta(hours=WORKSPACE_TTL_HOURS + 1)
        mark = f"lab-workspace|{old.isoformat()}"
        await connection.execute(f"COMMENT ON DATABASE \"{name}\" IS '{mark}'")
    finally:
        await connection.close()

    removed = await workspaces.sweep()

    assert removed == 1
    assert await workspaces.find("dvdrental", "a:первый") is None
