"""Миграции: применимость, обратимость и покрытие индексами.

Ни одна ревизия никогда не откатывалась и не проверялась ничем. Здесь цепочка
целиком применяется к пустой базе, откатывается до нуля и накатывается снова —
на настоящем PostgreSQL, том же, что в проде.

Заодно проверяется то, ради чего половина ревизии писалась: каждый внешний
ключ имеет индекс, а уникальность почты стоит на нормализованном адресе.
"""

import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Connection, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.community.postgres import PostgresContainer

from app.migrations.policy import include_object
from app.models import Base
from tests.conftest import POSTGRES_IMAGE

# Последняя ревизия цепочки: сюда обязан приезжать пустой накат.
HARDENING_REVISION = "0048_news_google_feeds_back"

# Минимальное число таблиц, по которому видно, что схема развернулась.
MIN_TABLES = 20


def _config(dsn: str) -> Config:
    """Конфигурация Alembic, нацеленная на указанную базу."""
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", dsn)
    return config


async def _query(dsn: str, sql: str) -> list[tuple[object, ...]]:
    """Читает результат запроса асинхронным драйвером — psycopg2 в проекте нет."""
    engine = create_async_engine(dsn, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(text(sql))
            return [tuple(row) for row in result]
    finally:
        await engine.dispose()


@pytest.fixture(scope="module")
def migrated_dsn() -> Iterator[str]:
    """Отдельная база, поднятая только миграциями — без `create_all`.

    Так проверяется именно цепочка ревизий, а не метаданные моделей: схема,
    которую создаёт `create_all`, и схема, которую строят миграции, — два
    разных артефакта, и расходятся они молча.
    """
    with PostgresContainer(POSTGRES_IMAGE, driver="asyncpg") as container:
        dsn = container.get_connection_url()
        command.upgrade(_config(dsn), "head")
        yield dsn


async def test_chain_reaches_head(migrated_dsn: str) -> None:
    """Цепочка применяется к пустой базе целиком."""
    version = await _query(migrated_dsn, "SELECT version_num FROM alembic_version")

    assert version == [(HARDENING_REVISION,)]


async def test_exercises_are_loaded_with_their_solutions(migrated_dsn: str) -> None:
    """Задания приезжают вместе с миграцией, а не заводятся руками.

    Это и есть смысл ревизии: до неё заданий в базе не было ни одного, а
    эталоны лежали в бандле фронтенда. Пустая таблица означала бы, что
    проверка по-прежнему нечем не пользуется.
    """
    rows = await _query(
        migrated_dsn,
        "SELECT count(*), count(*) FILTER (WHERE solution <> '') FROM lab_exercises",
    )

    assert rows == [(5, 5)]


async def test_every_foreign_key_has_an_index(migrated_dsn: str) -> None:
    """Внешний ключ без индекса — просмотр дочерней таблицы на каждом каскаде.

    Восемнадцать таких ключей делали удаление одного пользователя операцией,
    просматривающей комментарии, голоса, реакции, уведомления и журнал выдачи
    целиком — под блокировкой и без таймаута.
    """
    uncovered = await _query(
        migrated_dsn,
        """
        SELECT c.conrelid::regclass::text || '.' || a.attname
        FROM pg_constraint c
        JOIN LATERAL unnest(c.conkey) WITH ORDINALITY AS k(attnum, ord) ON k.ord = 1
        JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.attnum
        WHERE c.contype = 'f'
          AND NOT EXISTS (
            SELECT 1 FROM pg_index i
            WHERE i.indrelid = c.conrelid AND i.indkey[0] = k.attnum
          )
        ORDER BY 1
        """,
    )

    assert uncovered == [], f"внешние ключи без индекса: {[row[0] for row in uncovered]}"


async def test_email_uniqueness_is_normalised(migrated_dsn: str) -> None:
    """Уникальность стоит на `lower(email)`, а не на самом столбце.

    Индекс назывался `ix_users_email_lower` и индексировал сырой столбец: все
    обращения к почте идут через нормализацию, и EXPLAIN показывал Seq Scan на
    каждой попытке входа. Заодно `User@x.com` и `user@x.com` были двумя
    разными аккаунтами.
    """
    definition = await _query(
        migrated_dsn,
        "SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_users_email_lower'",
    )

    assert definition, "индекс уникальности почты отсутствует"
    assert "lower((email)" in str(definition[0][0]).lower()
    assert "unique" in str(definition[0][0]).lower()


async def test_login_lookup_uses_the_index(migrated_dsn: str) -> None:
    """Запрос входа идёт по индексу.

    Проверяется планом, а не намерением: подсказок планировщику не даём.
    """
    plan = await _query(
        migrated_dsn,
        "EXPLAIN SELECT * FROM users WHERE lower(email) = 'someone@example.com'",
    )

    assert any("ix_users_email_lower" in str(row[0]) for row in plan), plan


async def test_partial_indexes_cover_the_working_sets(migrated_dsn: str) -> None:
    """Частичные индексы построены: их размер растёт с рабочим набором, а не с историей."""
    names = {
        str(row[0])
        for row in await _query(
            migrated_dsn,
            "SELECT indexname FROM pg_indexes WHERE schemaname = 'public'",
        )
    }

    assert {"ix_posts_live", "ix_comments_pending", "ix_refresh_tokens_live"} <= names


async def test_attachment_can_exist_before_its_comment(migrated_dsn: str) -> None:
    """Вложение загружается раньше комментария, поэтому связь необязательна.

    Столбец был NOT NULL, а загрузчик искал свободные вложения предикатом
    `comment_id IS NULL`: вся ветка вложений была недостижима, и таблица за всё
    время не получила ни одной строки.
    """
    nullable = await _query(
        migrated_dsn,
        """
        SELECT is_nullable FROM information_schema.columns
        WHERE table_name = 'comment_attachments' AND column_name = 'comment_id'
        """,
    )

    assert nullable == [("YES",)]


async def test_security_tables_exist(migrated_dsn: str) -> None:
    """Версия сессий и следы правок доехали до схемы."""
    columns = await _query(
        migrated_dsn,
        """
        SELECT table_name || '.' || column_name
        FROM information_schema.columns
        WHERE (table_name = 'users' AND column_name = 'token_version')
           OR (table_name = 'posts' AND column_name = 'edited_by_id')
           OR (table_name = 'newsletter_subscribers' AND column_name = 'confirm_token')
        ORDER BY 1
        """,
    )

    assert [row[0] for row in columns] == [
        "newsletter_subscribers.confirm_token",
        "posts.edited_by_id",
        "users.token_version",
    ]


async def test_magic_links_table_is_gone(migrated_dsn: str) -> None:
    """Таблица ссылок входа снята: письмо несёт только код.

    Проверка именно на отсутствие. Ссылку никто не выдаёт, и живая таблица
    означала бы хранилище ключей от чужих аккаунтов, которое никто не чистит.
    """
    tables = await _query(
        migrated_dsn,
        "SELECT table_name FROM information_schema.tables WHERE table_name = 'magic_links'",
    )

    assert tables == []


def test_downgrade_and_upgrade_round_trip() -> None:
    """Цепочка откатывается до нуля и накатывается снова.

    Все четырнадцать прежних ревизий объявляли `downgrade`, и ни одна из них
    ни разу не выполнялась. Объявленная обратимость — не обратимость.
    """
    with PostgresContainer(POSTGRES_IMAGE, driver="asyncpg") as container:
        dsn = container.get_connection_url()
        config = _config(dsn)

        command.upgrade(config, "head")
        command.downgrade(config, "base")
        command.upgrade(config, "head")

        tables = asyncio.run(
            _query(
                dsn,
                "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'",
            ),
        )
        assert int(str(tables[0][0])) > MIN_TABLES


async def test_schema_matches_the_models(migrated_dsn: str) -> None:
    """Схема из миграций совпадает с метаданными моделей.

    Остальные тесты создают схему через `create_all` и потому расхождения не
    видят по построению: они проверяют модели против моделей. Между тем именно
    расхождение здесь и есть самый дорогой вид ошибки — колонка, добавленная в
    модель без ревизии, работает у всех, кроме продовой базы, и обнаруживается
    отказом на первом же запросе после выкатки.

    Автогенератор сравнивает живую схему с метаданными и возвращает список
    операций, которые понадобились бы для сведения. Пустой список — это и есть
    совпадение.
    """
    engine = create_async_engine(migrated_dsn, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            diff = await connection.run_sync(_metadata_diff)
    finally:
        await engine.dispose()

    assert diff == [], f"схема разошлась с моделями: {diff}"


def _metadata_diff(connection: Connection) -> list[str]:
    """Расхождения схемы и моделей, приведённые к читаемым строкам.

    Индексы и ограничения, которые PostgreSQL заводит сам, из сравнения
    исключены: автогенератор предлагает их удалить, потому что в метаданных их
    нет, — но удалять нечего, они принадлежат самой СУБД.
    """
    context = MigrationContext.configure(
        connection,
        opts={
            "include_object": include_object,
            "compare_type": True,
        },
    )
    return [
        _describe(entry)
        for entry in compare_metadata(context, Base.metadata)
        if not _is_noise(entry)
    ]


def _is_noise(entry: object) -> bool:
    """Отличие, за которое отвечает СУБД, а не разработчик."""
    if not isinstance(entry, tuple) or not entry:
        return False
    action = str(entry[0])
    # Расширения ставит миграция напрямую, в метаданных их не бывает.
    return action in {"add_index", "remove_index"} and "pg_trgm" in str(entry)


def _describe(entry: object) -> str:
    """Короткая запись отличия: тип операции и объект, которого оно касается."""
    if isinstance(entry, tuple) and entry:
        return f"{entry[0]}: {entry[-1]}"
    return str(entry)
