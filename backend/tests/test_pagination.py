"""Курсорная пагинация и страницы со смещением."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.core.pagination import COUNT_CAP, MAX_OFFSET, Cursor, Page, PageParams, capped_count
from app.features.posts.models import Post


def test_cursor_survives_encode_decode() -> None:
    original = Cursor(created_at=datetime(2026, 8, 31, 12, 30, tzinfo=UTC), item_id=uuid4())

    restored = Cursor.decode(original.encode())

    assert restored.item_id == original.item_id
    assert restored.created_at == original.created_at


def test_encoded_cursor_is_url_safe_and_opaque() -> None:
    encoded = Cursor(created_at=datetime.now(UTC), item_id=uuid4()).encode()

    assert "=" not in encoded
    assert "/" not in encoded
    assert "+" not in encoded


def test_decoding_garbage_raises() -> None:
    with pytest.raises((ValidationError, ValueError)):
        Cursor.decode("не-курсор-а-мусор")


def test_page_reports_more_items_available() -> None:
    page = Page[int](items=[1, 2, 3], total=10, limit=3, offset=0)

    assert page.has_more


def test_page_on_last_chunk_has_no_more() -> None:
    page = Page[int](items=[9, 10], total=10, limit=3, offset=8)

    assert not page.has_more


def test_empty_page_is_consistent() -> None:
    page = Page[int](items=[], total=0, limit=20, offset=0)

    assert not page.has_more


def test_offset_is_capped() -> None:
    """Глубокое смещение отклоняется, а не выполняется.

    Смещение заставляет PostgreSQL прочитать и отбросить всё, что до него: на
    ста тысячах материалов `?offset=99000` — это девяносто девять тысяч строк
    ради двадцати отданных, и цена растёт с номером страницы. Живой читатель
    туда не доходит; доходят сканеры.
    """
    with pytest.raises(ValidationError):
        PageParams(limit=20, offset=MAX_OFFSET + 1)

    assert PageParams(limit=20, offset=MAX_OFFSET).offset == MAX_OFFSET


def test_total_at_the_cap_is_not_exact() -> None:
    """Счётчик, упёршийся в потолок, честно объявляет себя приблизительным."""
    exact = Page[int](items=[1], total=COUNT_CAP - 1, limit=20, offset=0)
    capped = Page[int](items=[1], total=COUNT_CAP, limit=20, offset=0)

    assert exact.is_total_exact
    assert not capped.is_total_exact


def test_capped_count_reads_no_more_than_the_cap() -> None:
    """Подсчёт обрезает набор до потолка, а не считает его целиком."""
    compiled = str(capped_count(select(Post.id)).compile())

    assert f"LIMIT {COUNT_CAP}" in compiled.replace("\n", " ") or ":param_1" in compiled
    assert "count(*)" in compiled
