"""Учебный PostgreSQL: выполнение запросов, права роли и слой знаний.

Кластер поднимается теми же файлами, что уезжают на стенд —
`deploy/sql/lab/*` и `deploy/scripts/initdb-lab.sh`. Проверять права,
переписанные для теста, значило бы проверять не то, что развёрнуто.
"""

from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Final

import pytest
from testcontainers.community.postgres import PostgresContainer

from app.features.lab.execution.sql import PostgresLabRunner

POSTGRES_IMAGE: Final = "postgres:17-alpine"
READONLY_PASSWORD: Final = "lab-reader-test"
AUTHOR_PASSWORD: Final = "lab-author-test"
KEEPER_PASSWORD: Final = "lab-keeper-test"
REPO_ROOT: Final = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="session")
def lab_cluster() -> Iterator[PostgresContainer]:
    """Учебный кластер, развёрнутый файлами стенда."""
    container = (
        PostgresContainer(
            POSTGRES_IMAGE,
            username="postgres",
            password="postgres",
            dbname="postgres",
            driver=None,
        )
        .with_env("LAB_READONLY_PASSWORD", READONLY_PASSWORD)
        .with_volume_mapping(
            str(REPO_ROOT / "deploy" / "sql" / "lab"),
            "/docker-entrypoint-initdb.d/sql",
            "ro",
        )
        .with_volume_mapping(
            str(REPO_ROOT / "deploy" / "scripts" / "initdb-lab.sh"),
            "/docker-entrypoint-initdb.d/10-lab.sh",
            "ro",
        )
    )
    with container:
        yield container


@pytest.fixture(scope="session")
def lab_dsn(lab_cluster: PostgresContainer) -> str:
    """Строка подключения роли чтения к учебному кластеру."""
    host = lab_cluster.get_container_host_ip()
    port = lab_cluster.get_exposed_port(5432)
    return f"postgresql://lab_reader:{READONLY_PASSWORD}@{host}:{port}/postgres"


@pytest.fixture
async def runner(lab_dsn: str) -> AsyncIterator[PostgresLabRunner]:
    """Исполнитель поверх учебного кластера."""
    built = PostgresLabRunner(lab_dsn)
    try:
        yield built
    finally:
        await built.close()
