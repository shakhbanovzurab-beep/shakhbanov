"""Нарезка материалов на чанки."""

from itertools import pairwise

from app.features.search.chunking import chunk_markdown

# Раздел примерно той длины, что и в материалах блога: медиана около шестисот
# символов, девяносто процентов укладываются в семьсот.
SECTION = "Текст раздела про разложение ряда на тренд и остаток. " * 12


def _article(*headings: str) -> str:
    """Материал с лидом и перечисленными разделами."""
    return "Лид материала.\n\n" + "\n\n".join(f"## {h}\n\n{SECTION}" for h in headings)


def test_section_becomes_single_chunk() -> None:
    """Раздел блога целиком помещается в один чанк — так и задуман потолок."""
    chunks = chunk_markdown(_article("Первый", "Второй", "Третий"))

    assert [c.heading_path for c in chunks] == ["Первый", "Второй", "Третий"]


def test_heading_path_keeps_parent() -> None:
    """Подраздел наследует название родителя: «Ограничения» бывают разные."""
    markdown = f"## Обучение\n\n{SECTION}\n\n### Ограничения\n\n{SECTION}"

    chunks = chunk_markdown(markdown)

    assert chunks[1].heading_path == "Обучение / Ограничения"


def test_lead_joins_first_section() -> None:
    """Лид в одну строку отдельным вектором бесполезен."""
    chunks = chunk_markdown(_article("Постановка"))

    assert len(chunks) == 1
    assert chunks[0].heading_path == "Постановка"
    assert "Лид материала." in chunks[0].text


def test_code_block_is_never_split() -> None:
    """Половина функции не нужна ни одному из соседних чанков."""
    code = "\n".join(f"line_{index} = {index}" for index in range(40))
    markdown = f"## Код\n\n{SECTION}\n\n```python\n{code}\n```"

    chunks = chunk_markdown(markdown, max_chars=400, overlap_chars=80)

    fenced = [c for c in chunks if "```" in c.text]
    assert len(fenced) == 1
    assert fenced[0].text.count("```") == 2
    assert "line_39 = 39" in fenced[0].text


def test_long_section_is_split_with_overlap() -> None:
    """Мысль на стыке не должна теряться для обеих половин."""
    chunks = chunk_markdown(_article("Длинный"), max_chars=300, overlap_chars=100)

    assert len(chunks) > 1
    assert any(current.text[-60:] in nxt.text for current, nxt in pairwise(chunks))


def test_positions_are_dense_and_ordered() -> None:
    """Позиция — часть идентификатора точки Qdrant, дыр в ней быть не должно."""
    chunks = chunk_markdown(_article("А", "Б", "В"))

    assert [c.position for c in chunks] == list(range(len(chunks)))


def test_empty_markdown_yields_nothing() -> None:
    assert chunk_markdown("   ") == []
