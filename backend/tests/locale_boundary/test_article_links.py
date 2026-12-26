"""Ссылки в тексте статьи остаются в своей языковой версии."""

from pathlib import Path

import pytest

from app.core.config import settings
from app.features.posts.md_files import Article
from app.features.posts.md_links import link_problems
from app.shared.enums import Locale


def _article(body: str, locale: Locale) -> Article:
    name = "statya.en.md" if locale == Locale.EN else "statya.md"
    return Article(path=Path(name), meta={}, body=body, locale=locale)


@pytest.mark.parametrize(
    "body",
    [
        "See [the Russian guide](/blog/gradientnyy-spusk).",
        '<a href="/category/statistics">section</a>',
        f"[abs]({settings.site_url}/blog/ponyatie-vektora)",
    ],
)
def test_english_text_cannot_link_into_russian_version(body: str) -> None:
    assert link_problems(_article(body, Locale.EN))


@pytest.mark.parametrize(
    "body",
    [
        "См. [английскую версию](/en/blog/what-is-a-vector).",
        f'<a href="{settings.site_url}/en">главная</a>',
    ],
)
def test_russian_text_cannot_link_into_english_version(body: str) -> None:
    assert link_problems(_article(body, Locale.RU))


@pytest.mark.parametrize(
    ("body", "locale"),
    [
        ("[vector](/en/blog/what-is-a-vector)", Locale.EN),
        ("[вектор](/blog/ponyatie-vektora)", Locale.RU),
        ("[docs](https://docs.python.org/3/)", Locale.EN),
        ("![chart](/media/chart.png)", Locale.EN),
        ("[jump](#section)", Locale.RU),
    ],
)
def test_links_within_own_version_and_outside_pass(body: str, locale: Locale) -> None:
    assert link_problems(_article(body, locale)) == []
