"""Раздел «Коротко» собирается кодом, если автор его не написал.

Замер 13 октября: 8 из 57 проваленных за сутки черновиков упали на «нет
раздела „Коротко“», хотя факты для него автор отдавал полем `key_facts`.
"""

from app.features.news.emit import check_form
from app.features.news.summary import with_summary
from app.shared.enums import Locale

LEAD = "Google открыла доступ к Gemini 4 Argon 13 октября 2026 года."
FACTS = ["Цена — $2 за миллион токенов.", "Скидка на кэш — 95 %.", "Доступ — через API."]


def test_a_missing_section_is_built_from_key_facts_after_the_first_paragraph() -> None:
    article = {"body_md": f"{LEAD}\n\n## Что изменилось\n\nТекст.", "key_facts": FACTS}
    body = with_summary(article, Locale.RU)["body_md"]
    check_form(body, Locale.RU)
    assert body.startswith(f"{LEAD}\n\n## Коротко\n\n- Цена")
    assert body.index("## Коротко") < body.index("## Что изменилось")


def test_a_heading_written_its_own_way_is_renamed() -> None:
    for written in ("**Коротко**", "### Коротко", "## Коротко о главном", "Коротко:"):
        article = {"body_md": f"{LEAD}\n\n{written}\n\n- факт\n\n## Детали\n\nТекст."}
        check_form(with_summary(article, Locale.RU)["body_md"], Locale.RU)


def test_a_paragraph_starting_with_the_word_is_left_alone() -> None:
    """«Коротко говоря, …» — это текст, а не раздел."""
    body = f"{LEAD}\n\nКоротко говоря, модель дешевле.\n\n## Детали\n\nТекст."
    article = {"body_md": body, "key_facts": FACTS}
    fixed = with_summary(article, Locale.RU)["body_md"]
    assert "Коротко говоря, модель дешевле." in fixed
    assert "## Коротко\n" in fixed


def test_too_few_facts_build_nothing() -> None:
    """Меньше трёх фактов — раздела нет, и черновик падает на форме, как раньше."""
    article = {"body_md": f"{LEAD}\n\n## Детали\n\nТекст.", "key_facts": FACTS[:2]}
    assert with_summary(article, Locale.RU) == article


def test_english_key_points() -> None:
    article = {
        "body_md": "Google opened Gemini 4 Argon.\n\n## Pricing\n\nText.",
        "key_facts": ["One.", "Two.", "Three."],
    }
    check_form(with_summary(article, Locale.EN)["body_md"], Locale.EN)
