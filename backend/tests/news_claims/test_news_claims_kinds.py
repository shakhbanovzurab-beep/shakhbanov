"""Сверка утверждений: нормализация текста и проверка каждого вида — цитата, число, дата."""

import pytest

from app.features.news.claim_text import amount, normalize
from app.shared.enums import NewsClaimKind, NewsClaimStatus
from tests.news_claims.sample_source import _verifier


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("5", 5.0),
        ("82.1", 82.1),
        ("1,2 триллиона", 1.2e12),
        ("2 million", 2e6),
        ("300 млн", 3e8),
        ("1 234 567", 1234567.0),
        ("1,234,567", 1234567.0),
        ("не число", None),
    ],
)
def test_numbers_are_read_the_same_in_both_languages(raw: str, expected: float | None) -> None:
    """«1,2 триллиона» и «1.2 trillion» — одно значение, а не два."""
    assert amount(raw) == expected


def test_punctuation_and_quotes_do_not_change_the_text() -> None:
    """Кавычки-ёлочки у одного издания и прямые у другого — не разница."""
    assert normalize("«Это меняет всё», — сказал он") == normalize('"Это меняет всё" сказал он')


def test_a_quote_must_be_word_for_word() -> None:
    """Перефразированная цитата цитатой не является."""
    checker = _verifier()
    exact = checker.check(
        NewsClaimKind.QUOTE,
        "This changes the economics of inference",
        {"text": "This changes the economics of inference", "speaker": "Dario Amodei"},
    )
    assert exact.status is NewsClaimStatus.SUPPORTED
    assert exact.evidence_id == "e1"

    retold = checker.check(
        NewsClaimKind.QUOTE,
        "это перевернёт экономику вывода",
        {"text": "это перевернёт экономику вывода"},
    )
    assert retold.status is NewsClaimStatus.UNSUPPORTED


def test_a_number_needs_both_value_and_unit() -> None:
    """«2 миллиона токенов» и «2 миллиона долларов» — разные утверждения."""
    checker = _verifier()
    right = checker.check(
        NewsClaimKind.NUMBER,
        "2 million tokens",
        {"value": "2 million", "unit": "token"},
    )
    assert right.status is NewsClaimStatus.SUPPORTED

    wrong_unit = checker.check(
        NewsClaimKind.NUMBER,
        "2 million dollars",
        {"value": "2 million", "unit": "megawatt"},
    )
    assert wrong_unit.status is NewsClaimStatus.UNSUPPORTED


def test_a_nearly_right_number_is_not_right() -> None:
    """Допуск нулевой: «около 1,3 триллиона» вместо 1,2 — другое число."""
    checker = _verifier()
    invented = checker.check(
        NewsClaimKind.NUMBER,
        "83 percent on SWE-bench",
        {"value": "83", "unit": "percent"},
    )
    assert invented.status is NewsClaimStatus.UNSUPPORTED


def test_a_date_written_in_words_is_found() -> None:
    """Издания пишут дату прописью чаще, чем цифрами."""
    checker = _verifier()
    assert checker.check(NewsClaimKind.DATE, "14 сентября", {"date": "2026-09-14"}).status is (
        NewsClaimStatus.SUPPORTED
    )
    assert checker.check(NewsClaimKind.DATE, "1 января", {"date": "2026-01-01"}).status is (
        NewsClaimStatus.UNSUPPORTED
    )


def test_a_causal_claim_is_not_checked_at_all() -> None:
    """«Это приведёт к падению цен» — суждение, а не факт.

    Оно не «не подтверждено»: подтвердить его нечем ни человеку, ни машине, и
    смешивать это с выдуманным числом нельзя.
    """
    judged = _verifier().check(NewsClaimKind.CAUSAL, "это обрушит цены на вывод", {})
    assert judged.status is NewsClaimStatus.UNCHECKABLE
    assert not judged.counts
