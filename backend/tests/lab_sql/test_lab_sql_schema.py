"""Учебный PostgreSQL: слой знаний о данных."""

from redis.asyncio import Redis

from app.features.lab import datasets, introspect
from app.features.lab.execution.sql import PostgresLabRunner


async def test_schema_lists_the_tables_of_the_set(runner: PostgresLabRunner) -> None:
    schema = await runner.describe(datasets.require("dvdrental"))

    assert schema is not None
    assert [table.name for table in schema.tables] == [
        "actor",
        "address",
        "city",
        "country",
        "customer",
        "film",
        "film_actor",
        "inventory",
        "language",
        "rental",
    ]


async def test_primary_keys_are_marked(runner: PostgresLabRunner) -> None:
    """`contype` приезжает байтами: сравнение с 'p' молча не срабатывало."""
    schema = await runner.describe(datasets.require("dvdrental"))

    assert schema is not None
    film = next(table for table in schema.tables if table.name == "film")
    assert [column.name for column in film.columns if column.primary_key] == ["film_id"]


async def test_composite_primary_key_is_marked(runner: PostgresLabRunner) -> None:
    schema = await runner.describe(datasets.require("dvdrental"))

    assert schema is not None
    link = next(table for table in schema.tables if table.name == "film_actor")
    assert [column.name for column in link.columns if column.primary_key] == ["film_id", "actor_id"]


async def test_foreign_keys_become_references(runner: PostgresLabRunner) -> None:
    schema = await runner.describe(datasets.require("dvdrental"))

    assert schema is not None
    film = next(table for table in schema.tables if table.name == "film")
    language = next(column for column in film.columns if column.name == "language_id")
    assert language.references == "language.language_id"


async def test_relations_describe_the_join(runner: PostgresLabRunner) -> None:
    """Без связей Leo собирает JOIN наугад."""
    schema = await runner.describe(datasets.require("dvdrental"))

    assert schema is not None
    chain = {(relation.from_table, relation.to): relation.on for relation in schema.relations}
    assert chain[("city", "country")] == "city.country_id = country.country_id"


async def test_notes_come_from_database_comments(runner: PostgresLabRunner) -> None:
    """Назначение таблицы живёт там же, где таблица, — в COMMENT."""
    schema = await runner.describe(datasets.require("dvdrental"))

    assert schema is not None
    rental = next(table for table in schema.tables if table.name == "rental")
    assert "прокат" in rental.note.lower()
    year = next(
        column
        for table in schema.tables
        if table.name == "film"
        for column in table.columns
        if column.name == "release_year"
    )
    assert year.note is not None


async def test_samples_are_real_rows(runner: PostgresLabRunner) -> None:
    """Выдуманные примеры хуже отсутствующих: по ним агент делает выводы."""
    schema = await runner.describe(datasets.require("dvdrental"))

    assert schema is not None
    country = next(table for table in schema.tables if table.name == "country")
    assert {row["country"] for row in country.sample} <= {
        "Brazil",
        "Argentina",
        "India",
        "Japan",
        "Germany",
        "Canada",
        "Mexico",
        "Nigeria",
    }
    assert country.sample != []


async def test_caveats_explain_what_the_schema_cannot(runner: PostgresLabRunner) -> None:
    schema = await runner.describe(datasets.require("dvdrental"))

    assert schema is not None
    assert any("release_year" in caveat for caveat in schema.caveats)


async def test_schema_is_served_from_cache_on_the_second_call(
    runner: PostgresLabRunner,
    redis_client: Redis,
) -> None:
    """Обход каталога стоит десятка запросов, а панель открывается у каждого задания."""
    summary = datasets.require("dvdrental")
    async with runner.acquire("dvdrental") as connection:
        first = await introspect.cached_schema(connection, summary, [], redis_client)
        stored = await redis_client.get(f"{introspect.CACHE_PREFIX}dvdrental")
        second = await introspect.cached_schema(connection, summary, [], redis_client)

    assert stored is not None
    assert first == second


async def test_unloaded_dataset_has_no_schema_to_read(runner: PostgresLabRunner) -> None:
    """Исполнитель, к которому набор не подключён, не выдумывает состав."""
    assert await runner.describe(datasets.require("employees")) is None
