"""Контракт сообщений Leo: форма блоков."""

import pytest

from app.features.leo.blocks import (
    COLLAPSE_AFTER_LINES,
    MAX_TABLE_ROWS,
    ChartBlock,
    ChartPoint,
    CodeBlock,
    MathBlock,
    QuoteBlock,
    TableBlock,
    TextBlock,
    ToolBlock,
)
from app.shared.enums import Locale


def test_text_block_defaults_to_assistant() -> None:
    block = TextBlock(text="Ответ")

    assert block.type == "text"
    assert block.role == "assistant"


def test_tool_block_carries_status() -> None:
    block = ToolBlock(tool="search_blog", note="3 релевантных материала")

    assert block.model_dump() == {
        "type": "tool",
        "tool": "search_blog",
        "note": "3 релевантных материала",
        "status": "ok",
    }


def test_code_block_marks_long_snippets() -> None:
    short = CodeBlock(lang="python", code="x = 1")
    long = CodeBlock(lang="python", code="\n".join(f"x{i} = {i}" for i in range(20)))

    assert not short.is_long
    assert long.is_long
    assert long.code.count("\n") + 1 > COLLAPSE_AFTER_LINES


def test_code_block_is_not_runnable_by_default() -> None:
    assert CodeBlock(lang="sql", code="SELECT 1").runnable is False


def test_table_block_truncates_long_output() -> None:
    block = TableBlock(
        columns=["m", "n"],
        rows=[[f"2026-{i:02d}", i] for i in range(1, 31)],
        note="30 строк",
    )

    truncated = block.truncated(Locale.RU)

    assert len(truncated.rows) == MAX_TABLE_ROWS
    assert truncated.note is not None
    assert "ещё 10 строк" in truncated.note


def test_short_table_is_left_alone() -> None:
    block = TableBlock(columns=["a"], rows=[["1"], ["2"]], note="2 строки")

    assert block.truncated(Locale.RU) is block


def test_math_block_keeps_latex_unwrapped() -> None:
    block = MathBlock(latex="y(t) = T(t) + S(t)", caption="Аддитивная декомпозиция")

    assert not block.latex.startswith("$")
    assert block.model_dump()["type"] == "math"


def test_chart_block_carries_series_and_highlight() -> None:
    block = ChartBlock(
        kind="bar",
        title="Сезонная компонента",
        series=[ChartPoint(label="Q1", value=42), ChartPoint(label="Q4", value=96)],
        highlight="Q4",
    )

    dumped = block.model_dump()
    assert dumped["kind"] == "bar"
    assert dumped["series"][1] == {"label": "Q4", "value": 96.0}
    assert dumped["highlight"] == "Q4"


def test_chart_kind_is_restricted() -> None:
    with pytest.raises(ValueError, match="kind"):
        ChartBlock(kind="pie", series=[])  # type: ignore[arg-type]


def test_quote_block_carries_attribution() -> None:
    """Расширение контракта: приводимый текст, а не карточка источника."""
    block = QuoteBlock(text="Сезонность не шум.", author="Зураб Шахбанов", source="stl")

    assert block.model_dump() == {
        "type": "quote",
        "text": "Сезонность не шум.",
        "author": "Зураб Шахбанов",
        "source": "stl",
    }


def test_quote_needs_only_the_text() -> None:
    block = QuoteBlock(text="Без подписи.")

    assert block.author is None
    assert block.source is None
