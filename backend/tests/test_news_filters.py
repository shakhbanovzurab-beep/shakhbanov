"""Дешёвые отсевы новостного конвейера: адрес, близость текстов, свежесть, тема."""

from datetime import UTC, datetime, timedelta

import pytest

from app.features.news.filters import (
    SYNDICATION_SIMILARITY,
    canonical_url,
    freshness,
    from_future,
    is_syndication,
    similarity,
    text_fingerprint,
    too_old,
    topic_of,
    url_fingerprint,
)

NOW = datetime(2026, 9, 14, 12, 0, tzinfo=UTC)

#: Заголовок с лидом в том виде, в каком приходит из ленты. Все проверки на
#: близость идут от него, чтобы сравнивать сопоставимое.
ORIGINAL = (
    "Anthropic releases Claude Opus 5 with a 2M token context window. "
    "The model is available today via the API and claude.ai, the company said "
    "in a blog post."
)


@pytest.mark.parametrize(
    ("dirty", "clean"),
    [
        ("HTTPS://WWW.Example.COM/News/", "https://example.com/News"),
        ("https://example.com/a?utm_source=x&id=7", "https://example.com/a?id=7"),
        ("https://example.com/a?b=2&a=1", "https://example.com/a?a=1&b=2"),
        ("https://example.com/a#section", "https://example.com/a"),
        ("https://example.com/a/amp", "https://example.com/a"),
        ("https://example.com/a/index.html", "https://example.com/a"),
        ("https://example.com:443/a", "https://example.com/a"),
        ("https://example.com", "https://example.com/"),
    ],
)
def test_canonical_url_strips_what_does_not_address_content(dirty: str, clean: str) -> None:
    assert canonical_url(dirty) == clean


def test_path_case_survives_canonicalisation() -> None:
    """Хост регистронезависим, путь — нет: /News и /news могут быть разными."""
    assert canonical_url("https://example.com/News") != canonical_url("https://example.com/news")


def test_fingerprint_is_shared_by_addresses_of_one_page() -> None:
    first = url_fingerprint("https://www.example.com/a?utm_campaign=mail")
    second = url_fingerprint("https://example.com/a/#top")
    assert first == second


def test_syndication_is_recognised() -> None:
    """Тот же текст под переписанным заголовком — одна публикация."""
    reprint = (
        "Claude Opus 5 is here. The model is available today via the API and "
        "claude.ai, the company said in a blog post, and comes with a 2M token "
        "context window."
    )
    assert similarity(ORIGINAL, reprint) > SYNDICATION_SIMILARITY
    assert is_syndication(ORIGINAL, reprint)


def test_independent_report_is_not_a_duplicate() -> None:
    """Своя заметка другого издания — подтверждение, и терять её нельзя.

    Это главное свойство порога: ошибка в эту сторону стоит новости, потому
    что подтверждать событие станет некому.
    """
    other_outlet = (
        "Anthropic has launched its newest frontier model. Opus 5 handles two "
        "million tokens of context and rolls out to developers immediately, "
        "with pricing unchanged from the previous generation."
    )
    assert similarity(ORIGINAL, other_outlet) < SYNDICATION_SIMILARITY
    assert not is_syndication(ORIGINAL, other_outlet)


def test_one_added_word_does_not_make_a_new_publication() -> None:
    edited = ORIGINAL.replace("The model", "The new model")
    assert is_syndication(ORIGINAL, edited)


def test_unrelated_news_of_one_topic_are_far_apart() -> None:
    rival = (
        "OpenAI opens its o5 reasoning model to all paying developers. Pricing "
        "starts at two dollars per million input tokens and the rollout "
        "finishes this week."
    )
    assert similarity(ORIGINAL, rival) < 0.2


def test_empty_texts_are_not_similar() -> None:
    """Пустая пара не должна оказаться дублем всего подряд."""
    assert similarity("", "") == 0.0
    assert not is_syndication("", "the a in")


def test_text_fingerprint_ignores_order_and_punctuation() -> None:
    first = text_fingerprint("Anthropic ships Opus 5. Developers get access.")
    second = text_fingerprint("Developers get access! Anthropic ships Opus 5")
    assert first == second


def test_text_fingerprint_separates_different_news() -> None:
    assert text_fingerprint(ORIGINAL) != text_fingerprint("OpenAI ships o5 today")


def test_freshness_halves_every_eighteen_hours() -> None:
    assert freshness(NOW, NOW) == pytest.approx(1.0)
    assert freshness(NOW - timedelta(hours=18), NOW) == pytest.approx(0.5)
    assert freshness(NOW - timedelta(hours=36), NOW) == pytest.approx(0.25)


def test_freshness_of_unknown_date_is_zero() -> None:
    """Без даты события свежести нет: её нельзя предположить в свою пользу."""
    assert freshness(None, NOW) == 0.0


def test_stale_event_is_dropped() -> None:
    assert too_old(NOW - timedelta(hours=49), NOW)
    assert not too_old(NOW - timedelta(hours=47), NOW)
    assert not too_old(None, NOW)


def test_embargoed_date_is_seen_as_future() -> None:
    assert from_future(NOW + timedelta(hours=2), NOW)
    assert not from_future(NOW + timedelta(minutes=1), NOW)
    assert not from_future(None, NOW)


@pytest.mark.parametrize(
    ("text", "topic"),
    [
        ("Google releases Gemini 3 language model", "llm"),
        ("Новая нейросеть обучена на кластере", "ai"),
        ("Figure humanoid robot picks parts in a factory", "robotics"),
        ("Nvidia unveils a new GPU accelerator", "chips"),
        ("Researchers publish a jailbreak for aligned models", "security"),
        ("EU AI Act enters into force", "policy"),
        ("Скидки на пылесосы к выходным", None),
    ],
)
def test_topic_detection(text: str, topic: str | None) -> None:
    assert topic_of(text) == topic
