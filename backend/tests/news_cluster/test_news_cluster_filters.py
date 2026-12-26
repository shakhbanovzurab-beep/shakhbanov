"""Сборка событий: дешёвый отсев до модели и имена участников."""

from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.cluster import Clusterer
from app.features.news.cluster_triage import triage
from app.features.news.filters import common_names, entities, identifying
from app.shared.enums import NewsCandidateState
from tests.news_cluster.cluster_fakes import NOW, _candidate, _Embedder, _source


async def test_cheap_filters_drop_what_needs_no_model(session: AsyncSession) -> None:
    """Здесь отваливается основная часть найденного, и это главная экономия."""
    feed = await _source(session, domain="e.com", org="E")
    off_topic = await _candidate(session, feed, title="Best vacuum cleaners of the year")
    stale = await _candidate(
        session,
        feed,
        title="OpenAI ships a model",
        at=NOW - timedelta(hours=60),
    )
    embargo = await _candidate(
        session,
        feed,
        title="Anthropic will ship a model",
        at=NOW + timedelta(hours=3),
    )
    fine = await _candidate(session, feed, title="OpenAI ships o5 today")

    assert triage(off_topic, NOW) == "off_topic"
    assert triage(stale, NOW) == "stale"
    assert triage(embargo, NOW) == "embargoed"
    assert triage(fine, NOW) is None


async def test_an_unread_candidate_is_not_judged_by_its_draft_title(
    session: AsyncSession,
) -> None:
    """У находки из карты сайта заголовок взят из адреса.

    «claude corps» вместо «Introducing Claude Corps» — судить по такому о теме
    значит отсеять материал за то, что мы его не открыли. Кандидат остаётся
    как есть и дождётся чтения.
    """
    feed = await _source(session, domain="e.com", org="E")
    candidate = await _candidate(session, feed, title="claude corps")
    candidate.summary = None
    await session.flush()

    assert triage(candidate, NOW) == "unread"

    report = await Clusterer(session, _Embedder({})).run()
    assert report.embedded == 0
    assert report.rejected == 0, "ждущий чтения — не отказ, и метрику он не портит"
    assert candidate.state is NewsCandidateState.NEW, "состояние не тронуто"
    assert candidate.reject_reason is None


async def test_a_blacklisted_source_is_not_read(session: AsyncSession) -> None:
    feed = await _source(session, domain="bad.com", org="Bad", blacklisted=True)
    candidate = await _candidate(session, feed, title="OpenAI ships o5 today")
    assert triage(candidate, NOW) == "source_blacklisted"


async def test_the_worst_tier_is_not_read(session: AsyncSession) -> None:
    feed = await _source(session, domain="junk.com", org="Junk", tier=4)
    candidate = await _candidate(session, feed, title="OpenAI ships o5 today")
    assert triage(candidate, NOW) == "source_tier"


def test_domain_words_do_not_name_anyone() -> None:
    """Замер: все ложные слияния шли по общему слову, верные — по имени.

    Заголовок статьи набран с прописных целиком, поэтому «Learning» и
    «Transformers» выглядят именами собственными и ими не являются.
    """
    title = "Type Diversity Enables Transformers to Generalize Learning"
    assert {"learning", "transformers"} <= entities(title), "синтаксически это имена"
    assert not {"learning", "transformers"} & identifying(title), "но никого не называют"


def test_a_name_survives_the_filter() -> None:
    names = identifying("Anthropic CEO Dario Amodei says the industry needs time")
    assert "amodei" in names
    assert "anthropic" in names


def test_a_word_common_in_the_stream_stops_being_a_name() -> None:
    """Список общих слов нельзя держать руками — поток говорит это сам."""
    stream = [f"Polarization Fusion for Task {index}" for index in range(10)]
    common = common_names(stream)
    assert "polarization" in common
    assert identifying("Polarization Fusion beats Hardflow", common) == {"hardflow"}
