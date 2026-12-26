"""Провайдер понарошку для агента Leo: сценарий ответов и готовые реплики модели.

Общий для наборов Leo: граф, контракт, чекпоинтер, отмена и руки агента
проверяются на одном и том же сценарии вместо настоящей модели.
"""

from collections.abc import AsyncIterator
from typing import Any

from app.features.leo.completion import Completion, Final, StreamChunk, TextDelta, ToolInvocation
from app.features.leo.llm import OpenRouterClient


class ScriptedLLM(OpenRouterClient):
    """Заглушка провайдера: отдаёт заранее заданную последовательность ответов."""

    def __init__(self, script: list[Completion]) -> None:
        super().__init__()
        self._script = list(script)
        self.calls: list[list[dict[str, Any]]] = []

    async def complete(self, messages: list[dict[str, Any]], **_: Any) -> Completion:
        """Возвращает следующий ответ сценария."""
        self.calls.append(list(messages))
        return self._script.pop(0) if self._script else Completion(content="Готово.")

    async def stream(
        self,
        messages: list[dict[str, Any]],
        **_: Any,
    ) -> AsyncIterator[StreamChunk]:
        """Тот же сценарий, разложенный на куски.

        Текст отдаётся по словам: так проверяется, что агент собирает ответ
        из кусков, а не полагается на то, что он приходит целиком.
        """
        completion = await self.complete(messages)
        for index, word in enumerate(completion.content.split(" ")):
            yield TextDelta(text=word if index == 0 else f" {word}")
        yield Final(completion=completion)


def answer(text: str, **kwargs: Any) -> Completion:
    """Финальный ответ модели."""
    return Completion(content=text, prompt_tokens=100, completion_tokens=50, **kwargs)


def wants(tool: str, arguments: dict[str, Any]) -> Completion:
    """Ответ модели с запросом вызова инструмента."""
    return Completion(
        content="",
        tool_calls=[ToolInvocation(call_id="call-1", name=tool, arguments=arguments)],
        prompt_tokens=80,
        completion_tokens=20,
    )
