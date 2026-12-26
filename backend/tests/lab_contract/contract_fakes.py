"""Контракт учебной среды: адреса, исполнитель-регистратор и разбор ответов."""

import json
from typing import Any

from app.features.lab.execution.base import LabRunner
from app.features.lab.schemas import ExecuteRequest, ExecutionResult, LabLanguage


def only(runner: LabRunner) -> dict[LabLanguage, LabRunner]:
    """Один исполнитель на все три языка: проверяется сервис, а не выбор."""
    return {"python": runner, "sql": runner, "pyspark": runner}


API = "/api/v1/lab"


RUN_PATHS = {"python": "/execute/python", "sql": "/execute/sql", "pyspark": "/execute/pyspark"}


class RecordingRunner(LabRunner):
    """Исполнитель, который ничего не делает, но помнит, о чём его просили."""

    def __init__(self) -> None:
        self.seen: list[ExecuteRequest] = []

    async def run(self, request: ExecuteRequest, owner: str) -> ExecutionResult:
        """Запоминает запрос и отвечает пустым успехом."""
        del owner
        self.seen.append(request)
        return ExecutionResult(status="success")


def _keys(payload: Any) -> set[str]:
    """Все имена ключей вложенного JSON."""
    if isinstance(payload, dict):
        return set(payload) | {k for v in payload.values() for k in _keys(v)}
    if isinstance(payload, list):
        return {k for item in payload for k in _keys(item)}
    return set()


def _events(body: str) -> list[dict[str, Any]]:
    """Разбирает тело SSE в список полезных нагрузок."""
    parsed: list[dict[str, Any]] = []
    for frame in body.replace("\r\n", "\n").split("\n\n"):
        data = "\n".join(
            line.removeprefix("data:").lstrip(" ")
            for line in frame.split("\n")
            if line.startswith("data:")
        )
        if data:
            parsed.append(json.loads(data))
    return parsed
