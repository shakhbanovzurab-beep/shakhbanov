"""Ответ модели: завершение целиком, вызовы инструментов и куски потока."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ToolInvocation:
    """Запрос модели на вызов инструмента."""

    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass(slots=True)
class Completion:
    """Ответ модели вместе с расходом токенов."""

    content: str
    tool_calls: list[ToolInvocation] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    finish_reason: str | None = None
    model: str | None = None

    @property
    def wants_tools(self) -> bool:
        """Модель просит вызвать инструменты вместо финального ответа."""
        return bool(self.tool_calls)


@dataclass(slots=True)
class TextDelta:
    """Очередной кусок текста ответа."""

    text: str


@dataclass(slots=True)
class ReasoningDelta:
    """Кусок размышлений модели.

    Рассуждающие модели сначала выдают этот поток и лишь потом сам ответ.
    Читателю он не показывается дословно, но по нему видно, что модель занята,
    а не что связь оборвалась.
    """

    text: str


@dataclass(slots=True)
class Final:
    """Ход модели собран целиком: текст, вызовы инструментов и расход."""

    completion: "Completion"


StreamChunk = TextDelta | ReasoningDelta | Final
