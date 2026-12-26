"""Гейт стратегии поиска при публикации (G-17): каждое требование — отказ с номером."""

from pathlib import Path

import pytest

from app.features.posts.md_checks import problems
from app.features.posts.md_files import collect
from app.features.posts.md_strategy import CLUSTERS, cluster_position
from app.features.posts.strategy_baseline import load, ratchet, strategy_problems
from tests.md_samples import ARTICLE

SOURCES = "## Источники\n\n- [Документация PostgreSQL](https://www.postgresql.org/docs/)\n"


def _found(tmp_path: Path, text: str, name: str = "material.md") -> list[str]:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return problems(collect([path])[0])


def _in(slug: str) -> str:
    """Образец материала, перенесённый в рубрику `slug` с её названиями."""
    cluster = CLUSTERS[slug]
    return (
        ARTICLE.replace("category_slug: analytics", f"category_slug: {slug}")
        .replace("category: Аналитика", f"category: {cluster.name}")
        .replace("category_en: Analytics", f"category_en: {cluster.name_en}")
    )


def _rules(found: list[str]) -> set[str]:
    return {item.split("[", 1)[1].split("]", 1)[0] for item in found if "[" in item}


def test_compliant_material_passes(tmp_path: Path) -> None:
    assert _found(tmp_path, ARTICLE) == []


@pytest.mark.parametrize(
    ("before", "after", "rule"),
    [
        (
            'seo_title: "Тестовый материал — заголовок для выдачи"',
            "seo_title: " + "т" * 61,
            "C-01/seo_title",
        ),
        (
            'seo_description: "Описание для выдачи, короткое и осмысленное."',
            "seo_description: " + "о" * 161,
            "C-01/seo_description",
        ),
        ('cover_url: "https://shakhbanov.org/media/test-cover.png"\n', "", "C-01/cover"),
        ('cover_alt: "Схема тестового материала"\n', "", "C-01/cover_alt"),
        ("category_slug: analytics", "category_slug: misc", "D-15/category"),
        ("category: Аналитика", "category: АНАЛИТИКА", "D-15/category_name"),
        ("category_en: Analytics\n", "", "D-15/category_name"),
        ("## Раздел\n", "#### Раздел\n", "C-02/headings"),
        ("Первый абзац материала.", "слово " * 81, "C-03/first_paragraph"),
        (SOURCES, "", "E-13/sources"),
        ("Второй абзац.", "Смотрите [тут](https://example.com).", "L-03/anchors"),
    ],
)
def test_each_requirement_is_enforced(tmp_path: Path, before: str, after: str, rule: str) -> None:
    """Нарушение называет номер требования из стратегии."""
    assert before in ARTICLE
    assert rule in _rules(_found(tmp_path, ARTICLE.replace(before, after, 1)))


def test_guide_needs_three_sources(tmp_path: Path) -> None:
    """Гайд кластера 1 опирается минимум на три первоисточника (E-13)."""
    guide = _in("deploy")
    assert "E-13/sources" in _rules(_found(tmp_path, guide))


def test_news_needs_no_cover(tmp_path: Path) -> None:
    """Обложка — требование к статье; новости машина пишет без картинок."""
    news = _in("news")
    news = news.replace('cover_url: "https://shakhbanov.org/media/test-cover.png"\n', "")
    news = news.replace('cover_alt: "Схема тестового материала"\n', "")
    assert _found(tmp_path, news) == []


def test_sections_are_the_owners_list() -> None:
    """Список разделов закрыт и идёт в порядке владельца (D-15, 12.10.2026)."""
    assert len(CLUSTERS) == 19
    assert cluster_position("news") == 1
    assert cluster_position("uplift-modeling") == 19
    assert cluster_position("interviews") is None


@pytest.mark.parametrize("slug", list(CLUSTERS))
def test_every_section_accepts_its_names(tmp_path: Path, slug: str) -> None:
    """Материал в любой рубрике списка с её названиями проходит D-15."""
    rules = _rules(_found(tmp_path, _in(slug)))
    assert not {rule for rule in rules if rule.startswith("D-15")}


def test_text_without_sections_is_rejected(tmp_path: Path) -> None:
    """Без разделов оглавлению не из чего собраться."""
    text = ARTICLE.split("Первый абзац", maxsplit=1)[0] + "Первый абзац материала.\n"
    assert any("разделов" in item for item in _found(tmp_path, text, "flat.md"))


def test_baseline_forgives_only_recorded_debt(tmp_path: Path) -> None:
    """Записанный долг старого материала пропускается, новое нарушение — нет."""
    path = tmp_path / "old.md"
    path.write_text(ARTICLE.replace(SOURCES, ""), encoding="utf-8")
    material = collect([path])[0]

    assert strategy_problems(material, {"old.md": ["E-13/sources"]}) == []
    assert strategy_problems(material, {"old.md": ["C-01/cover"]})
    assert strategy_problems(material, {"other.md": ["E-13/sources"]})


def test_ratchet_only_shrinks(tmp_path: Path) -> None:
    """Исправленное уходит из базы, а новое нарушение туда не попадает."""
    path = tmp_path / "old.md"
    path.write_text(ARTICLE.replace("Первый абзац материала.", "слово " * 81), encoding="utf-8")
    base = tmp_path / "baseline.json"
    base.write_text('{"old.md": ["E-13/sources"]}', encoding="utf-8")

    assert ratchet(collect([path]), base) == {}
    assert load(base) == {}
