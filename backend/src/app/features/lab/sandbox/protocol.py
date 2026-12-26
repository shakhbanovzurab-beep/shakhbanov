"""Протокол с ядром: строки вывода ядра в формы контракта и чтение канала до тишины."""

import asyncio
import json
from collections.abc import Callable
from typing import Any, Final

from app.features.lab.outputs import (
    CommOutput,
    ErrorOutput,
    HtmlOutput,
    ImageOutput,
    LabOutput,
    StreamOutput,
    TableColumn,
    TableOutput,
    ValueOutput,
    WidgetOutput,
)


class KernelGoneError(RuntimeError):
    """Ядро закрыло канал: процесс погиб между запусками."""


def _stream(message: dict[str, Any]) -> LabOutput:
    """Кусок печати."""
    return StreamOutput(name=message["name"], text=message["text"])


def _value(message: dict[str, Any]) -> LabOutput:
    """Значение последнего выражения."""
    return ValueOutput(text=message["text"], execution_count=message.get("count"))


def _error(message: dict[str, Any]) -> LabOutput:
    """Ошибка ячейки."""
    return ErrorOutput(
        ename=message["ename"],
        evalue=message["evalue"],
        traceback=list(message.get("traceback", [])),
    )


def _image(message: dict[str, Any]) -> LabOutput:
    """Картинка matplotlib."""
    return ImageOutput(mime=message["mime"], data=message["data"])


def _html(message: dict[str, Any]) -> LabOutput:
    """Интерактивная визуализация."""
    return HtmlOutput(html=message["html"], height=message.get("height"))


def _widget(message: dict[str, Any]) -> LabOutput:
    """Место виджета в выводе."""
    return WidgetOutput(model_id=message["model_id"])


def _comm(message: dict[str, Any]) -> LabOutput:
    """Сообщение канала виджета."""
    return CommOutput(
        msg_type=message["msg_type"],
        comm_id=message["comm_id"],
        target_name=message.get("target_name", ""),
        data=message.get("data", {}),
        metadata=message.get("metadata", {}),
        buffers=list(message.get("buffers", [])),
    )


def _table(message: dict[str, Any]) -> LabOutput:
    """Датафрейм."""
    return TableOutput(
        columns=[TableColumn(**column) for column in message["columns"]],
        rows=message["rows"],
        total_rows=message["total_rows"],
        truncated=message["truncated"],
        note=message.get("note"),
    )


# Каждому виду сообщения ядра — свой перевод. Таблицей, а не цепочкой
# условий: видов уже шесть, и седьмой не должен требовать правки ветвления.
_OUTPUTS: Final[dict[str, Callable[[dict[str, Any]], LabOutput]]] = {
    "stream": _stream,
    "value": _value,
    "error": _error,
    "image": _image,
    "html": _html,
    "table": _table,
    "widget": _widget,
    "comm": _comm,
}


def output_of(message: dict[str, Any]) -> LabOutput | None:
    """Переводит сообщение ядра в вывод контракта."""
    translate = _OUTPUTS.get(str(message.get("kind")))
    return translate(message) if translate else None


async def drain(stream: asyncio.StreamReader) -> list[LabOutput]:
    """Дочитывает ответ прерванной ячейки и возвращает её вывод.

    Возвращает, а не выбрасывает: до остановки ячейка успела что-то
    напечатать, и это ровно то, ради чего нажимали «Остановить». Собственную
    ошибку прерывания отбрасываем — причину называет агент.
    """
    collected: list[LabOutput] = []
    while True:
        line = await stream.readline()
        if not line:
            raise KernelGoneError
        message = json.loads(line)
        if message.get("kind") == "done":
            return collected
        if message.get("kind") == "error":
            continue
        output = output_of(message)
        if output is not None:
            collected.append(output)
