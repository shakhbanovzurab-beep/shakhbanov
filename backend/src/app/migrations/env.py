"""Окружение Alembic: онлайн-миграции поверх асинхронного движка."""

import asyncio
from typing import Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext
from sqlalchemy import Connection, pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.core.config import MIGRATION_SESSION_LIMITS, settings
from app.core.db import UtcDateTime
from app.migrations.policy import include_object
from app.models import Base

config = context.config
# Заданный снаружи адрес важнее настроек: так миграции применяются к любой
# базе — тестовой, резервной, — не подменяя окружение процесса. Без этого
# `config.set_main_option` из вызывающего кода молча игнорировался, и цепочку
# нельзя было прогнать нигде, кроме продовой базы.
#
# `%` удваивается: настройки Alembic — это configparser с интерполяцией, и
# процентная кодировка пароля в адресе (`%2A`, `%23`) читается им как
# подстановка. Чтение (`get_main_option`) возвращает адрес как был. Без этого
# первая же выкатка на базу Timeweb с таким паролем падала на миграциях.
if not config.get_main_option("sqlalchemy.url", ""):
    config.set_main_option("sqlalchemy.url", settings.alembic_dsn.replace("%", "%%"))
target_metadata = Base.metadata


def render_item(
    type_: str,
    obj: object,
    autogen_context: AutogenContext,
) -> str | Literal[False]:
    """Рендерит кастомные типы их DDL-эквивалентом.

    Миграция не должна импортировать код приложения: она обязана применяться
    и после того, как этот код изменится или исчезнет.
    """
    del autogen_context
    if type_ == "type" and isinstance(obj, UtcDateTime):
        return "sa.DateTime(timezone=True)"
    return False


def run_migrations_offline() -> None:
    """Генерирует SQL без подключения к базе."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url", settings.alembic_dsn),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Синхронная часть, выполняемая внутри соединения."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
        include_object=include_object,
        render_item=render_item,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Поднимает асинхронный движок и прогоняет миграции."""
    section: dict[str, str] = config.get_section(config.config_ini_section, {})
    connectable = async_engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args={"server_settings": MIGRATION_SESSION_LIMITS},
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    """Точка входа для онлайн-режима."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

