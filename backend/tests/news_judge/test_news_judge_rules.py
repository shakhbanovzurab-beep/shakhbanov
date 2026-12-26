"""Оценка событий: правила без сети — отбор перед моделью, реестр участников, отложка."""

from datetime import timedelta

import pytest

from app.core.config import settings
from app.features.news.entities import ACTOR, MENTION, SUBJECT, Registry, link
from app.features.news.entity_models import NewsEntity
from app.features.news.judge import RECHECK, _held_until, worth_asking
from app.features.news.models import NewsEvent
from app.shared.enums import NewsEntityKind, NewsEventState
from tests.news_judge.judge_fakes import NOW


def test_an_event_without_a_reason_never_reaches_the_model() -> None:
    """Отбор по числам перед первым платным шагом.

    Одиночная заметка без подтверждений — это одна ссылка, и разбирать её за
    деньги незачем. Порог строже, чем кажется нужным, и это из замера: первая
    редакция пропускала любое событие второго эшелона, то есть весь arXiv, —
    разбора удостаивались 88% находок.
    """
    for tier in (2, 3, 4):
        quiet = NewsEvent(
            title="x",
            topic="ai",
            event_at=NOW,
            first_seen_at=NOW,
            independent_orgs=1,
            best_tier=tier,
            has_official=False,
        )
        assert not worth_asking(quiet, NOW), f"уровень {tier} без второго голоса"


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"best_tier": 1}, "первоисточник"),
        ({"independent_orgs": 2}, "подтверждено"),
        ({"has_official": True}, "официальный анонс"),
    ],
)
def test_one_good_reason_is_enough(changes: dict[str, object], why: str) -> None:
    event = NewsEvent(
        title="x",
        topic="ai",
        event_at=NOW,
        first_seen_at=NOW,
        independent_orgs=1,
        best_tier=3,
        has_official=False,
    )
    for key, value in changes.items():
        setattr(event, key, value)
    assert worth_asking(event, NOW), why


def test_an_event_off_topic_or_stale_is_not_asked_about() -> None:
    fresh = NewsEvent(
        title="x",
        topic=None,
        event_at=NOW,
        first_seen_at=NOW,
        independent_orgs=3,
        best_tier=1,
        has_official=True,
    )
    assert not worth_asking(fresh, NOW), "без темы разбирать нечего"

    old = NewsEvent(
        title="x",
        topic="ai",
        event_at=NOW - timedelta(days=3),
        first_seen_at=NOW - timedelta(days=3),
        independent_orgs=3,
        best_tier=1,
        has_official=True,
    )
    assert not worth_asking(old, NOW), "на границе интереса платить не за что"


def test_the_registry_knows_a_participant_by_any_spelling() -> None:
    """«OpenAI», «Open AI» и «ChatGPT maker» — один участник."""
    registry = Registry(
        [
            NewsEntity(
                kind=NewsEntityKind.ORG,
                name="OpenAI",
                aliases=["openai", "open ai", "chatgpt maker"],
                importance=0.95,
            ),
        ],
    )
    assert registry.find("Open AI") is not None
    assert registry.find("ChatGPT maker") is not None
    assert registry.find("неизвестный стартап") is None


def test_importance_is_taken_from_the_strongest_participant() -> None:
    """В событии «OpenAI и безымянный стартап» важен OpenAI.

    Среднее наказывало бы за подробность: чем больше имён нашлось, тем ниже
    была бы оценка.
    """
    registry = Registry(
        [
            NewsEntity(kind=NewsEntityKind.ORG, name="OpenAI", aliases=["openai"], importance=0.95),
            NewsEntity(kind=NewsEntityKind.ORG, name="Cohere", aliases=["cohere"], importance=0.6),
        ],
    )
    assert registry.importance(["OpenAI", "Cohere"]) == 0.95
    assert registry.importance(["никому не известные"]) < 0.5


def test_the_actor_outranks_the_subject() -> None:
    """Событие об OpenAI и событие, где OpenAI упомянут, — разные новости."""
    registry = Registry(
        [
            NewsEntity(kind=NewsEntityKind.ORG, name="OpenAI", aliases=["openai"], importance=0.95),
        ],
    )
    event = NewsEvent(title="x", first_seen_at=NOW)
    links = link(event, registry, actors=["OpenAI"], subjects=["OpenAI"])
    assert [item.role for item in links] == [ACTOR]
    assert MENTION != SUBJECT


def test_a_hold_ends_when_the_window_closes() -> None:
    """Отложка ждёт закрытия окна, а не целого окна заново.

    Прежняя редакция назначала `now + window` при каждой оценке: событию, до
    конца окна которому оставался час, доставалось ещё шесть. На холодном
    старте вчерашний поток уезжал ждать до вечера.
    """
    event = NewsEvent(
        title="Вышло шесть часов назад, окно почти закрылось",
        topic="llm",
        state=NewsEventState.TRACKING,
        event_at=NOW - timedelta(hours=5),
        first_seen_at=NOW - timedelta(minutes=10),
    )

    until = _held_until(event, NOW)

    assert until < NOW + timedelta(hours=settings.news_window_h), "целого окна заново не ждём"
    assert until >= NOW + RECHECK, "но и не пересматриваем в тот же миг"


def test_a_closed_window_still_pauses_before_the_next_look() -> None:
    """Оценка стоит вызова модели, и крутить её впустую нельзя."""
    event = NewsEvent(
        title="Вышло вчера",
        topic="llm",
        state=NewsEventState.TRACKING,
        event_at=NOW - timedelta(hours=19),
        first_seen_at=NOW - timedelta(minutes=10),
    )

    assert _held_until(event, NOW) == NOW + RECHECK
