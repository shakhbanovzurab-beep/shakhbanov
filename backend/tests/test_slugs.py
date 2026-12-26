"""Человекопонятные адреса: транслитерация под Яндекс и slug под Google."""

import pytest

from app.shared.enums import Locale
from app.shared.slugs import SLUG_MAX_LENGTH, numbered_slug, slugify_title


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Градиентный спуск", "gradientnyy-spusk"),
        ("Ложная сезонность", "lozhnaya-sezonnost"),
        ("Что такое STL", "chto-takoe-stl"),
        ("Хи-квадрат и цепи Маркова", "hi-kvadrat-cepi-markova"),
        ("Щавель, ёж и объезд", "schavel-ezh-obezd"),
        ("Юля я́ вижу", "yulya-ya-vizhu"),
    ],
)
def test_russian_titles_follow_yandex_transliteration(title: str, expected: str) -> None:
    """Таблица Яндекса: `й`/`ы` → y, `х` → h, `ц` → c, `щ` → sch, знаки — ничто."""
    assert slugify_title(title, Locale.RU) == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Gradient descent explained", "gradient-descent-explained"),
        ("The Art of the Time Series", "art-time-series"),
        ("Don't repeat yourself", "dont-repeat-yourself"),
        ("Naïve Bayes, über alles", "naive-bayes-uber-alles"),
    ],
)
def test_english_titles_stay_natural(title: str, expected: str) -> None:
    """Английский адрес не транслитерируется — только чистится."""
    assert slugify_title(title, Locale.EN) == expected


def test_slug_is_trimmed_at_a_word_boundary() -> None:
    """Обрубок посреди слова читателю ничего не сообщает."""
    slug = slugify_title("Проверка гипотез на своих данных без готовых библиотек", Locale.RU)

    assert len(slug) <= SLUG_MAX_LENGTH
    assert not slug.endswith("-")
    assert all(part for part in slug.split("-"))


def test_long_title_is_cut_to_the_limit() -> None:
    slug = slugify_title("Автокорреляция " * 20, Locale.RU)

    assert len(slug) <= SLUG_MAX_LENGTH


def test_stopwords_leave_meaning_in_place() -> None:
    """Предлоги уходят, а вопросительное слово остаётся: за ним ходят в поиск."""
    assert slugify_title("Как выбрать период в STL", Locale.RU) == "kak-vybrat-period-stl"


def test_title_made_only_of_stopwords_still_yields_an_address() -> None:
    """Вычистить адрес до пустой строки нельзя: страница обязана где-то жить."""
    assert slugify_title("И на", Locale.RU) == "i-na"


def test_title_without_letters_falls_back() -> None:
    assert slugify_title("!!! ???", Locale.RU) == "post"


def test_numbered_variant_keeps_the_length_limit() -> None:
    base = "a" * SLUG_MAX_LENGTH

    variant = numbered_slug(base, 12)

    assert variant.endswith("-12")
    assert len(variant) <= SLUG_MAX_LENGTH
