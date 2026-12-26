"""Что брокер принимает и что отдаёт: заявки сессий и отчёты о стенде."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.features.lab.broker.layout import Flavor
from app.features.lab.limits import (
    MAX_INPUT_CHARS,
)


class SandboxRequest(BaseModel):
    """Кому и для чего поднимается песочница."""

    session: Annotated[str, Field(min_length=1, max_length=128)]
    owner: Annotated[str, Field(min_length=1, max_length=128)]
    # Разновидность выбирает не клиент, а язык, на котором он пишет: значение
    # приходит из перечисления, а не строкой из запроса, и попасть в описание
    # контейнера может только одно из двух известных.
    flavor: Flavor = "python"


class ExecuteRequest(SandboxRequest):
    """Ячейка на исполнение."""

    code: Annotated[str, Field(min_length=1)]
    keep_state: bool = False
    timeout_ms: Annotated[int, Field(ge=1)]


class CommRequest(SandboxRequest):
    """Сообщение виджету в песочнице сессии."""

    comm_id: Annotated[str, Field(min_length=1, max_length=128)]
    msg_type: Literal["comm_msg", "comm_close"] = "comm_msg"
    data: dict[str, Any] = Field(default_factory=dict)
    buffers: list[str] = Field(default_factory=list)
    timeout_ms: Annotated[int, Field(ge=1)]


class CatalogRequest(BaseModel):
    """Каталог наборов для одного читателя.

    Сессии здесь нет намеренно: каталог кладётся на читателя — он один на все
    его песочницы, как и общий каталог результатов.
    """

    owner: Annotated[str, Field(min_length=1, max_length=128)]
    payload: Annotated[str, Field(min_length=1)]


class BindRequest(SandboxRequest):
    """Датафрейм, посчитанный на учебной базе, — в переменную сессии."""

    name: Annotated[str, Field(min_length=1, max_length=64)]
    arrow: Annotated[str, Field(min_length=1)]
    timeout_ms: Annotated[int, Field(ge=1)]


class InputAnswer(SandboxRequest):
    """Ответ читателя на `input()` в песочнице сессии."""

    text: Annotated[str, Field(max_length=MAX_INPUT_CHARS)]


class InputAccepted(BaseModel):
    """Дошёл ли ответ до ядра."""

    delivered: bool


class InstallRequest(SandboxRequest):
    """Пакеты на установку."""

    packages: Annotated[list[str], Field(min_length=1, max_length=32)]


class SandboxView(BaseModel):
    """Песочница в отчёте брокера."""

    id: str
    # Читатель и язык: одна песочница обслуживает все сессии этой пары.
    key: str
    owner: str
    uid: int
    age_seconds: float
    idle_seconds: float
    cpu_seconds: float
    memory_bytes: float
    memory_peak_bytes: float


class BrokerHealth(BaseModel):
    """Состояние стенда."""

    status: str
    sandboxes: int
    capacity: int
    running: int
    queue_depth: int
    queue_waiting: int
    cleanup_failures: int
    memory_available_mb: int
    room: int


class SandboxUsage(BaseModel):
    """Потребление одной сессии."""

    cpu_seconds: float
    memory_bytes: float
    packages_bytes: int


class InstallResponse(BaseModel):
    """Итог установки для читателя."""

    packages: list[str]
    bytes_written: int
    elapsed_ms: int
