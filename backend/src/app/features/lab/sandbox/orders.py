"""Приказы агенту песочницы и его ответы: запуск, сообщение виджету, привязка, ввод, здоровье."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.features.lab.limits import MAX_CODE_CHARS, MAX_INPUT_CHARS


class RunOrder(BaseModel):
    """Задание агенту: одна ячейка.

    Сессия — не контейнер, а область видимости внутри него. Ноутбук, консоль и
    каждое задание страницы — свои сессии одного читателя: переменные у них
    раздельные, а ядро общее.
    """

    session: Annotated[str, Field(min_length=1, max_length=200)] = "default"
    code: Annotated[str, Field(min_length=1, max_length=MAX_CODE_CHARS)]
    keep_state: bool = False
    timeout_ms: Annotated[int, Field(ge=1)]


class CommOrder(BaseModel):
    """Задание агенту: сообщение виджету.

    Ни кода, ни состояния: ядро только отдаёт сообщение адресату и
    возвращает то, что тот напечатал или показал.
    """

    session: Annotated[str, Field(min_length=1, max_length=200)] = "default"
    comm_id: Annotated[str, Field(min_length=1, max_length=128)]
    msg_type: Literal["comm_msg", "comm_close"] = "comm_msg"
    data: dict[str, Any] = Field(default_factory=dict)
    buffers: list[str] = Field(default_factory=list)
    timeout_ms: Annotated[int, Field(ge=1)]


class BindOrder(BaseModel):
    """Задание агенту: положить датафрейм в переменную сессии.

    Ни кода, ни ячейки: результат уже посчитан на учебной базе, и ядру
    остаётся развернуть поток Arrow в датафрейм своего языка.
    """

    session: Annotated[str, Field(min_length=1, max_length=200)] = "default"
    name: Annotated[str, Field(min_length=1, max_length=64)]
    # Поток Arrow IPC в base64: канал заданий построчный и двоичного не носит.
    arrow: Annotated[str, Field(min_length=1)]
    timeout_ms: Annotated[int, Field(ge=1)]


class InputOrder(BaseModel):
    """Ответ читателя на `input()`."""

    text: Annotated[str, Field(max_length=MAX_INPUT_CHARS)]


class InputAccepted(BaseModel):
    """Дошёл ли ответ до ядра.

    Не ошибка, а признак: ячейка могла кончиться, пока читатель набирал, и
    отвечать в этом случае уже некому. Для брокера это обычный ответ.
    """

    delivered: bool


class AgentHealth(BaseModel):
    """Состояние песочницы."""

    status: str
    busy: bool
    execution_count: int
    kernel: bool
