"""Утверждения с датой до месяца: и дата, и число в них сверяются.

Черновик о банкротстве Character.AI 13 октября: «В августе 2024 года Google
заключила сделку на $2,7 млрд» не подтвердилось, хотя TechCrunch писал «in
August 2024, Google struck a $2.7 billion deal». Дату до месяца сверка не
умела искать. И обратная дыра: в утверждении о дате проверялась только дата,
и выдуманная сумма при верном месяце прошла бы.
"""

import pytest

from app.features.news.claims import Verifier
from app.shared.enums import NewsClaimKind, NewsClaimStatus

SOURCE = (
    "But about a year later, in August 2024, Google struck a $2.7 billion deal to "
    "license the startup's models. By September 2022, the startup reached unicorn "
    "valuation with a $150 million fundraise."
)


@pytest.mark.parametrize(
    ("text", "normalized", "status"),
    [
        (
            "В августе 2024 года Google заключила сделку на $2,7 млрд.",
            {"date": "2024-08", "value": "2700000000", "currency": "USD"},
            NewsClaimStatus.SUPPORTED,
        ),
        (
            "В августе 2024 года Google заключила сделку на $5 млрд.",
            {"date": "2024-08", "value": "5000000000", "currency": "USD"},
            NewsClaimStatus.UNSUPPORTED,
        ),
        (
            "В марте 2023 года стартап привлёк $150 млн.",
            {"date": "2023-03", "value": "150000000", "currency": "USD"},
            NewsClaimStatus.UNSUPPORTED,
        ),
        (
            "В 2025 году компания заработала $5 млрд.",
            {"date": "2025", "value": "5000000000", "currency": "USD"},
            NewsClaimStatus.UNSUPPORTED,
        ),
        (
            "Character.AI основали в конце 2021 года.",
            {"date": "2021"},
            NewsClaimStatus.UNCHECKABLE,
        ),
    ],
    ids=["верные-месяц-и-сумма", "выдуманная-сумма", "чужой-месяц", "год-и-сумма", "только-год"],
)
def test_a_dated_claim_needs_its_date_and_its_number(
    text: str,
    normalized: dict[str, str],
    status: NewsClaimStatus,
) -> None:
    checked = Verifier({"techcrunch": SOURCE}).check(NewsClaimKind.DATE, text, normalized)
    assert checked.status is status


def test_a_month_claim_marked_as_a_number_is_still_checked_as_a_date() -> None:
    """Модель называла такие утверждения «числом» — род переводится в дату."""
    checked = Verifier({"techcrunch": SOURCE}).check(
        NewsClaimKind.NUMBER,
        "В сентябре 2022 года стартап привлёк $150 млн.",
        {"date": "2022-09", "value": "150000000", "currency": "USD"},
    )
    assert checked.status is NewsClaimStatus.SUPPORTED
