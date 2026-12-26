"""Голова агента: пустой диалог гостя и наблюдение о вызове."""

from app.features.leo.graph.state import Observation
from tests.leo_harness import conversation

__all__ = ["conversation", "seen"]


def seen(tool: str, *, ok: bool = True, kind: str = "run", detail: str = "") -> Observation:
    """Наблюдение о том, чем кончился вызов."""
    return Observation(tool=tool, ok=ok, kind=kind, detail=detail)  # type: ignore[arg-type]
