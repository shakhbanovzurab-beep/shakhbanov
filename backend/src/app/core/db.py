"""Асинхронный слой доступа к PostgreSQL на SQLAlchemy 2.0."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, cast
from uuid import UUID, uuid4

from sqlalchemy import CursorResult, DateTime, Dialect, Enum, MetaData, Result, func
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.core.config import APP_SESSION_LIMITS, settings
from app.shared.enums import (
    AudioStatus,
    ColdStartStrategy,
    DeviceType,
    EventType,
    FeedKind,
    Locale,
    ModerationStatus,
    NewsCandidateState,
    NewsClaimKind,
    NewsClaimStatus,
    NewsDecision,
    NewsDraftState,
    NewsEntityKind,
    NewsEventKind,
    NewsEventState,
    NotificationKind,
    PostStatus,
    PushStatus,
    RecSurface,
    SourceKind,
    Theme,
    UserRole,
)


class UtcDateTime(TypeDecorator[datetime]):
    """Гарантирует, что из БД всегда приходит aware-datetime в UTC.

    PostgreSQL с `timezone=True` отдаёт aware-значения сам, а SQLite — нет.
    Тип снимает эту разницу, чтобы доменный код никогда не встречал naive.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Приводит записываемое значение к UTC."""
        del dialect
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Достраивает таймзону, если бэкенд её потерял."""
        del dialect
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def str_enum(enum_cls: type[StrEnum]) -> Enum:
    """VARCHAR + CHECK, хранящий значения StrEnum.

    Без этого столбец объявлялся бы обычной строкой и ORM возвращала бы `str`
    вместо члена перечисления, ломая любое обращение к `.value`.
    """
    return Enum(
        enum_cls,
        native_enum=False,
        length=32,
        values_callable=lambda cls: [member.value for member in cls],
        validate_strings=True,
    )


_ENUM_TYPES: dict[Any, Any] = {
    enum_cls: str_enum(enum_cls)
    for enum_cls in (
        AudioStatus,
        ColdStartStrategy,
        FeedKind,
        DeviceType,
        EventType,
        Locale,
        ModerationStatus,
        NewsCandidateState,
        NewsClaimKind,
        NewsClaimStatus,
        NewsDecision,
        NewsDraftState,
        NewsEntityKind,
        NewsEventKind,
        NewsEventState,
        NotificationKind,
        PostStatus,
        PushStatus,
        RecSurface,
        SourceKind,
        Theme,
        UserRole,
    )
}

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Базовый класс всех ORM-моделей проекта."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    type_annotation_map: dict[Any, Any] = {  # noqa: RUF012
        datetime: UtcDateTime(),
        **_ENUM_TYPES,
    }


class UUIDPrimaryKeyMixin:
    """Первичный ключ UUIDv4: безопасен для публичных URL и шардирования."""

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)


class TimestampMixin:
    """Метки создания и обновления, проставляются на стороне БД."""

    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(),
        onupdate=func.now(),
        default=lambda: datetime.now(UTC),
    )


def affected_rows(result: Result[Any]) -> int:
    """Сколько строк затронул DELETE или UPDATE.

    `Session.execute` объявлен возвращающим `Result`, у которого счётчика нет:
    он появляется только у `CursorResult`, а им результат и является для
    любого изменяющего запроса. Приведение живёт в одном месте, чтобы не
    расползтись по слайсам вместе с подавлением проверки типов.
    """
    return int(cast("CursorResult[Any]", result).rowcount or 0)


def create_engine() -> AsyncEngine:
    """Создаёт движок с пулом, рассчитанным на сценарий «много коротких запросов»."""
    return create_async_engine(
        str(settings.postgres_dsn),
        echo=settings.db_echo,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={"server_settings": APP_SESSION_LIMITS},
    )


engine: AsyncEngine = create_engine()
session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
    engine,
    expire_on_commit=False,
    autoflush=False,
)


async def get_session() -> AsyncIterator[AsyncSession]:
    """Зависимость FastAPI: сессия на запрос с откатом при ошибке."""
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def dispose_engine() -> None:
    """Закрывает пул соединений при остановке приложения."""
    await engine.dispose()
