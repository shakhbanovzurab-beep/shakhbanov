"""Разбор ответа провайдера: события SSE, куски потока и сборка вызовов инструментов."""

import json
from dataclasses import dataclass
from typing import Any

from app.core.logging import get_logger
from app.features.leo.completion import ToolInvocation

log = get_logger(__name__)

@dataclass(slots=True)
class ToolCallDraft:
    """Вызов инструмента, приходящий по кускам.

    В потоке имя и аргументы прилетают фрагментами и опознаются по позиции
    в массиве, поэтому черновик собирается отдельно от готового вызова.
    """

    call_id: str = ""
    name: str = ""
    arguments: str = ""

    def absorb(self, fragment: dict[str, Any]) -> None:
        """Дописывает очередной фрагмент вызова."""
        if fragment.get("id"):
            self.call_id = str(fragment["id"])
        function = fragment.get("function") or {}
        if function.get("name"):
            self.name = str(function["name"])
        if function.get("arguments"):
            self.arguments += str(function["arguments"])

    def build(self) -> ToolInvocation:
        """Собирает готовый вызов инструмента."""
        return ToolInvocation(
            call_id=self.call_id,
            name=self.name,
            arguments=parse_arguments(self.arguments),
        )


def parse_arguments(raw: object) -> dict[str, Any]:
    """Разбирает аргументы вызова; на кривом JSON возвращает пустой словарь."""
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            log.warning("tool_arguments_unparsable", raw=raw[:200])
            return {}
        return dict(parsed) if isinstance(parsed, dict) else {}
    return {}


def sse_data(line: str) -> str | None:
    """Полезная нагрузка строки SSE; служебные строки дают None.

    Провайдер шлёт и комментарии вида «: OPENROUTER PROCESSING» — они держат
    соединение живым и в разбор попадать не должны.
    """
    if not line.startswith("data:"):
        return None
    payload = line[len("data:") :].strip()
    return payload or None


def absorb_chunk(
    body: dict[str, Any],
    drafts: dict[int, ToolCallDraft],
) -> tuple[str, str, str | None]:
    """Вбирает очередной кусок ответа.

    Возвращает текст ответа, текст размышлений и причину остановки. Черновики
    вызовов инструментов дополняются на месте: они копятся между кусками.
    """
    choices = body.get("choices") or []
    if not choices:
        return "", "", None

    choice = choices[0]
    delta = choice.get("delta") or {}

    for fragment in delta.get("tool_calls") or []:
        index = int(fragment.get("index", 0))
        drafts.setdefault(index, ToolCallDraft()).absorb(fragment)

    return (
        str(delta.get("content") or ""),
        str(delta.get("reasoning") or ""),
        choice.get("finish_reason"),
    )
