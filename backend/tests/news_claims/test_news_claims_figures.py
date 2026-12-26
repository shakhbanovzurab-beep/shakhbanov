"""Числа в сверке: что число, а что нет, и как оно пишется на двух языках.

Замер 13 октября на 18 проваленных черновиках: проверка браковала верные
утверждения из-за трёх ошибок разбора, и 8 черновиков из 18 вышли из отказа
после их исправления. Примеры ниже — из тех черновиков.
"""

from app.features.news.claim_text import amount, normalize, number_in
from app.features.news.claim_values import has_figure
from app.features.news.claims import Verifier
from app.shared.enums import NewsClaimKind, NewsClaimStatus

SOURCE = (
    "The MGX 1.2 spec adds a liquid-cooled 5,000A busbar and supports racks up to "
    "250kW. The Altair-1 satellite was built in Abu Dhabi by Orbitworks."
)


def test_english_thousands_separator_is_not_a_decimal_point() -> None:
    """«5,000A» в английском источнике — пять тысяч ампер, а не пять."""
    assert number_in(5000, normalize(SOURCE))


def test_a_unit_starting_with_k_is_not_a_thousand() -> None:
    """«250 kW» читалось как 250 000: буква «k» в начале «kW» была множителем."""
    assert number_in(250, normalize(SOURCE))
    assert amount("250k") == 250_000


def test_russian_decimal_comma_stays_a_decimal() -> None:
    russian = normalize("Стоимость — 1,125 млн рублей, рост на 0,125.")
    assert number_in(1_125_000, russian)
    assert number_in(0.125, russian)


def test_digits_inside_a_name_are_not_a_figure() -> None:
    assert not has_figure("Спутник Altair-1 построен компанией Orbitworks")
    assert not has_figure("NVIDIA Vera Rubin Ultra NVL72")
    assert has_figure("Altair-1 — первый из 50 спутников")


def test_a_claim_without_a_figure_is_checked_by_its_names() -> None:
    """Модель размечала «числом» утверждение о компании с цифрой в названии."""
    verifier = Verifier({"source": SOURCE})
    checked = verifier.check(
        NewsClaimKind.NUMBER,
        "Спутник Altair-1 построен в Абу-Даби компанией Orbitworks.",
        {"entity": "Orbitworks"},
    )
    assert checked.status is NewsClaimStatus.SUPPORTED


def test_a_real_number_is_still_checked_strictly() -> None:
    """Настоящее число без опоры в источнике по-прежнему не подтверждается."""
    verifier = Verifier({"source": SOURCE})
    checked = verifier.check(
        NewsClaimKind.NUMBER,
        "Шина питания рассчитана на 6000 ампер.",
        {"value": "6000", "unit": "A"},
    )
    assert checked.status is NewsClaimStatus.UNSUPPORTED
