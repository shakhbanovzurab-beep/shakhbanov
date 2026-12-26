"""Оценка события и решение по ней: числа, пороги и редакционные отказы."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import settings
from app.features.news.models import NewsCandidate, NewsEvent, NewsEventMember
from app.features.news.scoring import (
    Score,
    Signals,
    assemble,
    confidence,
    corroboration,
    date_agreement,
    decide,
    editorial_refusal,
    happened,
    nothing_to_add,
    significance,
    uniqueness,
    window,
)
from app.features.news.source_models import NewsSource
from app.features.news.triage import Verdict
from app.shared.enums import NewsDecision, NewsEventKind, SourceKind

NOW = datetime(2026, 9, 15, 12, 0, tzinfo=UTC)


def _event(
    *,
    orgs: int = 1,
    official: bool = False,
    tier: int = 2,
    at: datetime | None = NOW,
    seen: datetime | None = None,
    dates: tuple[datetime | None, ...] = (),
) -> NewsEvent:
    """Событие в памяти: оценка ничего не пишет и базы не требует."""
    event = NewsEvent(
        title="Событие",
        topic="ai",
        event_at=at,
        first_seen_at=seen or at or NOW,
        independent_orgs=orgs,
        best_tier=tier,
        has_official=official,
        names=["openai"],
    )
    event.members = [
        NewsEventMember(
            role="corroborating",
            candidate=NewsCandidate(
                title="Заметка",
                url="https://e.com/a",
                url_hash=f"{index:064d}",
                text_hash=f"{index:064d}",
                first_seen_at=seen or NOW,
                published_at=published,
                source=NewsSource(
                    domain=f"e{index}.com",
                    name=f"E{index}",
                    kind=SourceKind.MEDIA,
                    tier=tier,
                    org=f"Org {index}",
                ),
            ),
        )
        for index, published in enumerate(dates)
    ]
    return event


def _verdict(**changes: object) -> Verdict:
    """Разбор дешёвой модели с осмысленными значениями по умолчанию."""
    base: dict[str, object] = {
        "kind": NewsEventKind.LAUNCH,
        "gist": "Компания выпустила модель.",
        "actors": ["OpenAI"],
        "subjects": ["o5"],
        "event_date": None,
        "impact": 0.7,
        "new_facts": ["Модель выпущена", "Цена названа"],
    }
    return Verdict.model_validate(base | changes)


def _score(**changes: float | bool) -> Score:
    """Оценка с проходными значениями — меняется то, что проверяется."""
    base: dict[str, object] = {
        "significance": 0.7,
        "confidence": 0.8,
        "freshness": 0.9,
        "authority": 0.8,
        "uniqueness": 0.6,
        "total": 0.75,
        "entity_importance": 0.9,
        "impact": 0.7,
        "novelty": 0.9,
        "trend": 0.2,
        "independent_orgs": 2,
        "has_official": False,
        "first_party": False,
        "best_tier": 2,
        "new_facts": 2,
        "evidence_orgs": 2,
        "related": 2,
    }
    return Score(**(base | changes))  # type: ignore[arg-type]


def test_one_voice_is_not_a_confirmation() -> None:
    """Событие, о котором сказал один источник, ещё не новость."""
    assert corroboration(1, has_official=False) < corroboration(2, has_official=False)
    assert corroboration(0, has_official=False) == 0.0


def test_a_company_is_the_best_witness_about_itself() -> None:
    """Ждать, пока анонс подтвердит кто-то ещё, значит опоздать.

    Сторона узнает о выпуске от самой компании, и требовать от неё
    независимого подтверждения — требовать эха.
    """
    assert corroboration(1, has_official=True) > corroboration(2, has_official=False)


def test_many_voices_do_not_keep_adding() -> None:
    """Разница между одним голосом и двумя качественная, между тремя и пятью — нет."""
    assert corroboration(5, has_official=False) == corroboration(9, has_official=False)


def test_dates_that_disagree_lower_the_confidence() -> None:
    """Расхождение дат — признак, что кто-то датирует перепечатку сегодня."""
    agreed = _event(dates=(NOW, NOW - timedelta(hours=2)))
    apart = _event(dates=(NOW, NOW - timedelta(days=5)))
    assert date_agreement(agreed) == 1.0
    assert date_agreement(apart) == 0.5


def test_an_undated_event_is_neither_trusted_nor_punished() -> None:
    """Без даты сказать нечего, и выдумывать в свою пользу нельзя."""
    assert date_agreement(_event(at=None, dates=())) == 0.5


def test_confidence_does_not_depend_on_the_model() -> None:
    """Уверенность — про то, кто сказал, а не про то, как складно написано."""
    weak = confidence(_event(orgs=1, dates=(NOW,)), authority=0.4)
    strong = confidence(_event(orgs=3, dates=(NOW, NOW)), authority=0.9)
    assert strong > weak
    assert 0.0 <= weak <= 1.0


def test_the_actor_and_the_change_outweigh_the_rest() -> None:
    """Событие важно прежде всего тем, кто его совершил и что оно меняет."""
    big_actor = significance(entity_importance=0.95, impact=0.2, novelty=0.5, trend=0.0)
    hot_topic = significance(entity_importance=0.3, impact=0.2, novelty=0.5, trend=1.0)
    assert big_actor > hot_topic


def test_nothing_to_add_shows_as_low_uniqueness() -> None:
    """Одна заметка без контекста — это пересказ, а не статья."""
    alone = uniqueness(evidence_orgs=1, related=0)
    rich = uniqueness(evidence_orgs=3, related=2)
    assert alone < settings.news_min_uniqueness < rich


def test_an_advertisement_is_refused_however_high_it_scores() -> None:
    """Высокая оценка не делает статью из того, что статьёй не является."""
    refusal = editorial_refusal(_verdict(kind=NewsEventKind.NOT_NEWS), _score())
    assert refusal == "not_news"


def test_a_material_without_new_facts_is_refused() -> None:
    """Род события назван, а узнать из материала нечего."""
    assert editorial_refusal(_verdict(new_facts=[]), _score()) == "no_new_facts"


def test_repeating_ourselves_is_refused() -> None:
    assert editorial_refusal(_verdict(), _score(novelty=0.05)) == "repeats_ours"


def test_a_retelling_of_one_note_is_refused_but_only_after_the_window() -> None:
    """Широта доказательной базы растёт ровно в окне подтверждения.

    В первую минуту её нет ни у одного события, и ранняя проверка отвергала бы
    всё подряд за то, что подтверждения ещё не успели выйти.
    """
    thin = _score(uniqueness=0.1)
    assert editorial_refusal(_verdict(), thin) is None, "рано судить"

    waited = _event(orgs=2, at=NOW - timedelta(hours=8))
    assert nothing_to_add(waited, thin)

    decision, reason = decide(waited, _verdict(), thin, NOW)
    assert decision is NewsDecision.REJECT
    assert reason == "nothing_to_add"


def test_an_official_announcement_is_never_nothing_to_add() -> None:
    """Анонс компании о себе — первичный документ, а не чужая статья.

    «Нечего добавить» означает пересказ чужого материала. Иначе машина не
    смогла бы начать работу вовсе: в первый день связанных прошлых событий
    нет ни у чего, и отказ получал бы каждый анонс.
    """
    official = _event(official=True, tier=1, orgs=1, at=NOW - timedelta(hours=8))
    assert not nothing_to_add(official, _score(uniqueness=0.0, first_party=True))
    assert nothing_to_add(official, _score(uniqueness=0.0, first_party=False)), (
        "о чужом продукте — обычный пересказ"
    )


def test_a_good_event_passes_the_editorial_filter() -> None:
    assert editorial_refusal(_verdict(), _score()) is None


def test_a_fresh_event_waits_for_confirmation() -> None:
    """Подтверждений в первую минуту физически не существует.

    Агентство выйдет через двадцать минут. Без явного ожидания система либо
    публикует неподтверждённое, либо отвергает всё подряд.
    """
    event = _event(orgs=1, at=NOW - timedelta(minutes=10), seen=NOW - timedelta(minutes=10))
    decision, reason = decide(event, _verdict(), _score(), NOW)
    assert decision is NewsDecision.HOLD
    assert reason == "corroboration_window"


def test_breaking_waits_less_but_still_waits() -> None:
    """Официальный анонс тоже бывает отозван через час."""
    event = _event(official=True, tier=1, at=NOW - timedelta(minutes=5))
    assert window(event, NOW) == timedelta(minutes=settings.news_breaking_window_min)
    assert window(_event(tier=2), NOW) == timedelta(hours=settings.news_window_h)


def test_an_official_announcement_needs_no_second_voice() -> None:
    event = _event(official=True, tier=1, orgs=1, at=NOW - timedelta(hours=2))
    score = _score(confidence=0.95, first_party=True)
    decision, reason = decide(event, _verdict(), score, NOW)
    assert decision is NewsDecision.PUBLISH
    assert reason == "official_source"


def test_a_corporate_blog_about_someone_else_gets_no_shortcut() -> None:
    """Первоисточник по форме, пересказ по существу.

    На живом потоке блог NVIDIA, объявляющий о продукте партнёра, уезжал в
    публикацию по праву первоисточника — хотя действующим лицом в нём была
    другая компания.
    """
    event = _event(official=True, tier=1, orgs=1, at=NOW - timedelta(hours=2))
    score = _score(confidence=0.95, first_party=False)
    assert decide(event, _verdict(), score, NOW)[1] != "official_source"


def test_publication_needs_score_confidence_and_two_voices() -> None:
    """Ни одно из трёх условий не заменяет другого."""
    event = _event(orgs=2, at=NOW - timedelta(hours=8))
    assert decide(event, _verdict(), _score(), NOW)[0] is NewsDecision.PUBLISH

    quiet = _event(orgs=1, at=NOW - timedelta(hours=8))
    assert decide(quiet, _verdict(), _score(independent_orgs=1), NOW)[0] is not NewsDecision.PUBLISH

    unsure = _score(confidence=0.5)
    assert decide(event, _verdict(), unsure, NOW)[0] is not NewsDecision.PUBLISH


def test_a_middling_event_is_held_not_dropped() -> None:
    """Событие ещё может набрать подтверждения."""
    event = _event(orgs=1, at=NOW - timedelta(hours=8))
    decision, reason = decide(event, _verdict(), _score(total=0.5, independent_orgs=1), NOW)
    assert decision is NewsDecision.HOLD
    assert reason == "below_threshold"


def test_a_weak_event_is_rejected() -> None:
    event = _event(orgs=1, at=NOW - timedelta(hours=8))
    decision, reason = decide(event, _verdict(), _score(total=0.2, independent_orgs=1), NOW)
    assert decision is NewsDecision.REJECT
    assert reason == "low_score"


def test_an_event_that_never_got_confirmed_expires() -> None:
    """Новость, не набравшая подтверждений за двое суток, ею уже не станет."""
    old = NOW - timedelta(hours=settings.news_max_tracking_h + 1)
    event = _event(orgs=1, at=old, seen=old)
    decision, reason = decide(event, _verdict(), _score(), NOW)
    assert decision is NewsDecision.REJECT
    assert reason == "stale_unconfirmed"


def test_the_snapshot_explains_the_decision_a_month_later() -> None:
    """Ответ на «почему эта новость не вышла» обязан быть по числам."""
    event = _event(orgs=2, at=NOW, dates=(NOW, NOW))
    score = assemble(
        event,
        _verdict(),
        Signals(
            entity_importance=0.9,
            authority=0.8,
            novelty=0.9,
            trend=0.1,
            evidence_orgs=2,
            related=1,
        ),
        NOW,
    )
    snapshot = score.as_dict()

    assert set(snapshot) >= {
        "total",
        "significance",
        "confidence",
        "freshness",
        "authority",
        "uniqueness",
        "entity_importance",
        "impact",
        "novelty",
        "trend",
        "independent_orgs",
        "has_official",
        "new_facts",
        "evidence_orgs",
        "related",
    }
    assert snapshot["total"] == pytest.approx(score.total)
    assert 0.0 <= score.total <= 1.0


def test_the_corroboration_window_is_measured_from_the_event() -> None:
    """Окно ждёт чужие редакции, а не наше внимание.

    Замер с первого живого прогона: машину включили утром, в хранилище лежал
    вчерашний поток, и событие девятнадцатичасовой давности с двумя
    независимыми подтверждениями ушло ждать подтверждений ещё на шесть часов —
    потому что увидели мы его сорок минут назад. Подтверждения выходят от часа
    публикации, а не от часа, когда мы включились.
    """
    # Вышло вчера, увидено только что: ровно случай холодного старта.
    event = _event(
        orgs=2,
        tier=2,
        at=NOW - timedelta(hours=19),
        seen=NOW - timedelta(minutes=40),
    )
    assert happened(event, NOW) > window(event, NOW), "окно давно прошло"

    decision, reason = decide(event, _verdict(), _score(), NOW)
    assert reason != "corroboration_window", "ждать уже нечего"
    assert decision is NewsDecision.PUBLISH


def test_a_fresh_event_with_two_voices_does_not_wait() -> None:
    """Окно ждёт подтверждений, и пришедшие подтверждения его закрывают.

    Решение владельца 12 октября — новости первыми: три издания за двадцать
    минут прежде всё равно ждали шесть часов от события.
    """
    event = _event(orgs=2, at=NOW - timedelta(minutes=30))
    assert happened(event, NOW) < window(event, NOW), "полчаса — окно ещё идёт"

    decision, reason = decide(event, _verdict(), _score(), NOW)
    assert reason != "corroboration_window"
    assert decision is NewsDecision.PUBLISH


def test_a_fresh_event_with_one_voice_still_waits() -> None:
    """Один голос — не подтверждение: досрочный выход только при двух."""
    event = _event(orgs=1, at=NOW - timedelta(minutes=30))

    decision, reason = decide(event, _verdict(), _score(), NOW)
    assert decision is NewsDecision.HOLD
    assert reason == "corroboration_window"
