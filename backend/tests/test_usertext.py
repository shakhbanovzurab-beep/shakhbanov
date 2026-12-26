"""Нормализация присланного текста и попытки обойти лимит длины."""

import unicodedata

import pytest

from app.shared.usertext import MAX_MARKS_PER_CHARACTER, normalize_user_text, visible_length

LIMIT = 2000

# Невидимые символы, которыми набивают длину и переворачивают текст на экране.
INVISIBLE = [
    "\u200b",  # пробел нулевой ширины
    "\u200c",  # несоединитель нулевой ширины
    "\u200d",  # соединитель нулевой ширины
    "\ufeff",  # метка порядка байтов
    "\u00ad",  # мягкий перенос
    "\u202e",  # смена направления письма: строка читается задом наперёд
    "\u2066",  # изолят направления письма
    "\x00",  # нулевой байт
    "\ue000",  # частная область: у читателя на этом месте пустой квадрат
]


def test_zero_width_characters_do_not_count_towards_the_limit() -> None:
    """Пробел нулевой ширины невидим — места в лимите он занимать не должен."""
    padded = "текст" + "\u200b" * 5000

    assert visible_length(normalize_user_text(padded)) == len("текст")


@pytest.mark.parametrize("invisible", INVISIBLE)
def test_invisible_characters_are_stripped(invisible: str) -> None:
    assert normalize_user_text(f"да{invisible}нет") == "данет"


def test_compatibility_forms_are_expanded_before_measuring() -> None:
    """NFKC раскрывает лигатуру: считать её за один знак нельзя."""
    assert normalize_user_text("eﬃcient") == "efficient"
    assert normalize_user_text("ＰＲＩＶＥＴ") == "PRIVET"


def test_expansion_cannot_smuggle_text_past_the_limit() -> None:
    """Строка лигатур короче своего раскрытия — лимит меряется после него."""
    raw = "ﬃ" * LIMIT

    assert visible_length(normalize_user_text(raw)) == LIMIT * 3


def test_zalgo_is_capped() -> None:
    """Сотня диакритик рисует ту же самую букву."""
    zalgo = "а" + "\u0350" * 100

    normalized = normalize_user_text(zalgo)

    assert len(normalized) == 1 + MAX_MARKS_PER_CHARACTER
    assert visible_length(normalized) == 1


def test_combining_marks_are_not_charged_to_the_limit() -> None:
    assert visible_length("йе́") == 2


def test_living_languages_keep_their_marks() -> None:
    """Двух меток на знак хватает вьетнамскому и ивриту с огласовками.

    Нормализация вправе склеить букву с меткой в один знак — это и есть NFKC.
    Проверяем не побайтовое равенство, а что ни одна метка не потерялась.
    """
    vietnamese = "Tie\u0323\u0301ng Vie\u0323\u0301t"

    normalized = normalize_user_text(vietnamese)

    assert normalized == unicodedata.normalize("NFKC", vietnamese)
    assert unicodedata.normalize("NFD", normalized) == unicodedata.normalize("NFD", vietnamese)


def test_line_endings_and_spacing_are_unified() -> None:
    assert normalize_user_text("a\r\nb\r\n\n\n\nc   d  \n  ") == "a\nb\n\nc d"


def test_tabs_and_newlines_survive() -> None:
    assert normalize_user_text("код:\n\tx = 1") == "код:\n\tx = 1"


def test_whitespace_only_text_collapses_to_nothing() -> None:
    """Комментарий из одних невидимок пуст, а не длиной в тысячу знаков."""
    assert normalize_user_text("\u200b\u00ad \n\t\ufeff") == ""
