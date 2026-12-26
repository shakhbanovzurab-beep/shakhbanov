"""События потока `/leo/stream`: что читатель видит по мере работы агента.

Отдельно от блоков ответа намеренно. Блок — это часть готового ответа, а
событие — часть его доставки: они живут разное время и меняются по разным
поводам. Пока они лежали вместе, `blocks.py` тянул за собой словарь команд —
он нужен одному лишь `StreamCommand`, — и через него замыкалось кольцо
импортов: команды → страница → схемы лаборатории → блоки → команды. Из-за
кольца снимок блока нельзя было положить в квитанцию, хотя место ему там.

Формы обязаны совпадать с `StreamEvent` во фронтенде: расхождение проявится не
в CI, а у читателя.
"""

from typing import Literal

from pydantic import BaseModel

from app.features.leo.blocks import Block
from app.features.leo.commands import LeoCommand


class StreamStep(BaseModel):
    """Событие SSE `step`: строка о том, что агент делает прямо сейчас."""

    event: Literal["step"] = "step"
    text: str


class StreamDelta(BaseModel):
    """Событие SSE `delta`: очередной кусок текста ответа.

    Уходит по мере генерации, чтобы читатель видел ответ с первых токенов.
    Итоговые `block` приходят следом и заменяют накопленный текст.
    """

    event: Literal["delta"] = "delta"
    text: str


class StreamPreview(BaseModel):
    """Событие SSE `preview`: ответ в том виде, в каком он сейчас собран.

    `blocks` — то, что уже дописано и может рисоваться готовыми блоками;
    `tail` — незаконченный остаток, он показывается текстом, пока не станет
    блоком. Оба поля заменяют предыдущее состояние, а не дополняют его.
    """

    event: Literal["preview"] = "preview"
    blocks: list[Block]
    tail: str


class StreamBlock(BaseModel):
    """Событие SSE `block`: готовый блок ответа."""

    event: Literal["block"] = "block"
    block: Block


class StreamCommand(BaseModel):
    """Событие SSE `command`: что интерфейс должен выполнить.

    После него поток замолкает: ход остановлен и ждёт квитанции. Продолжение
    приходит отдельным потоком, когда интерфейс отчитается о выполнении.
    """

    event: Literal["command"] = "command"
    call_id: str
    command: LeoCommand


class StreamDone(BaseModel):
    """Событие SSE `done`: ответ собран целиком."""

    event: Literal["done"] = "done"
    message_id: str
