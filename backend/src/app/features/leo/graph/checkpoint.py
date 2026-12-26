"""Чекпоинтер графа: состояние переживает обрыв связи и перезапуск API.

В памяти процесса состояние не живёт. Реплик API несколько, и то, что знает
одна, для остальных не существует — то же правило, по которому в лаборатории
устроен реестр сессий. Поэтому чекпоинты лежат в PostgreSQL.

Драйвер здесь psycopg, а не asyncpg: официальный чекпоинтер написан на нём, и
переписывать его своими руками значило бы взять на себя формат чекпоинтов и
семантику незавершённых записей. Пул поднимается один на процесс и живёт
столько же, сколько приложение.

Таблицы создаёт миграция Alembic, а не старт приложения: DDL при старте
означал бы гонку между репликами и право приложения менять схему.
"""

import hashlib
from collections.abc import Sequence
from typing import Final, cast

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool

from app.core.config import settings
from app.core.logging import get_logger
from app.features.lab.schemas import LabExerciseBrief
from app.features.leo.graph.state import (
    ActionRecord,
    Attempt,
    LeoState,
    Observation,
    PlanStep,
    ToolRequest,
)
from app.features.leo.models import Conversation
from app.features.leo.page import BlockResult, LabBlockSnapshot, LabCellView, PageContext
from app.features.leo.schemas import Citation, TraceStep

log = get_logger(__name__)

# Соединение под чекпоинтер настраивается ровно так, как его ждёт библиотека:
# без автокоммита она не видит собственных записей, без dict_row не разбирает
# ответ, а подготовленные выражения ломаются на пуле с пересозданием сессий.
_CONNECTION: Final[dict[str, object]] = {
    "autocommit": True,
    "prepare_threshold": 0,
    "row_factory": dict_row,
}

# Наши типы в состоянии: библиотека сверяет разрешённое парой «модуль, имя»,
# и модуль сам по себе не подходит — так список молча не совпадал ни с чем, а
# прочитанный чекпоинт возвращал вместо снимка страницы и трассы пустоту.
# Поэтому здесь перечислены сами классы: имя берётся у класса, а не с рук, и
# переименование не оставит запись без пары.
_STATE_TYPES: Final = (
    LeoState,
    ToolRequest,
    PlanStep,
    Observation,
    ActionRecord,
    Attempt,
    PageContext,
    LabBlockSnapshot,
    LabCellView,
    BlockResult,
    LabExerciseBrief,
    Citation,
    TraceStep,
)

_SERDE: Final = JsonPlusSerializer(allowed_msgpack_modules=_STATE_TYPES)

_pool: AsyncConnectionPool[AsyncConnection[DictRow]] | None = None
_saver: AsyncPostgresSaver | None = None


def thread_id(conversation: Conversation) -> str:
    """Идентификатор потока графа: диалог вместе с владельцем.

    Владелец входит в ключ намеренно. Идентификатор диалога и так не
    подбирается, но поток — это состояние агента, и выводить его только из
    того, что приходит снаружи, значит держать дверь незапертой. Совпасть у
    разных читателей ключ не может, а подобрать чужой нельзя: для этого надо
    знать чужой идентификатор владельца.
    """
    owner = (
        f"u:{conversation.user_id}"
        if conversation.user_id is not None
        else f"a:{conversation.anonymous_id}"
    )
    digest = hashlib.blake2s(f"{owner}|{conversation.id}".encode(), digest_size=16)
    return digest.hexdigest()


async def open_checkpointer() -> AsyncPostgresSaver:
    """Поднимает пул и чекпоинтер. Вызывается один раз при старте."""
    global _pool, _saver  # noqa: PLW0603 — один пул на процесс
    if _saver is not None:
        return _saver

    pool = AsyncConnectionPool(
        conninfo=settings.checkpoint_dsn,
        max_size=settings.leo_checkpoint_pool_size,
        open=False,
        kwargs=_CONNECTION,
    )
    # Фабрика строк задаётся через `kwargs` пула, и типизатор её не видит: по
    # сигнатуре соединения отдают кортежи. Приведение фиксирует то, что на
    # деле настроено выше; задать это типом нельзя — обобщённый
    # `connection_class` psycopg в рантайме не принимает.
    _pool = cast("AsyncConnectionPool[AsyncConnection[DictRow]]", pool)
    await _pool.open(wait=True)
    _saver = AsyncPostgresSaver(_pool, serde=_SERDE)
    log.info("leo_checkpointer_ready", pool_size=settings.leo_checkpoint_pool_size)
    return _saver


async def close_checkpointer() -> None:
    """Гасит пул чекпоинтера при остановке приложения."""
    global _pool, _saver  # noqa: PLW0603 — освобождаем общий пул
    _saver = None
    if _pool is not None:
        await _pool.close()
        _pool = None


def checkpointer() -> AsyncPostgresSaver | None:
    """Действующий чекпоинтер; `None` — приложение не поднято."""
    return _saver


async def forget(conversations: Sequence[Conversation]) -> int:
    """Снимает состояние графа с перечисленных диалогов.

    Соединение берётся своё и на время уборки: задача живёт в воркере, а пул
    приложения поднят в API, и держать второй пул круглые сутки ради ночного
    прохода незачем.
    """
    if not conversations:
        return 0
    async with AsyncPostgresSaver.from_conn_string(
        settings.checkpoint_dsn,
        serde=_SERDE,
    ) as saver:
        for conversation in conversations:
            await saver.adelete_thread(thread_id(conversation))
    return len(conversations)
