"""Сборка событий: независимость подтверждений, официальность и центр события."""

from datetime import timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import vectors
from app.features.news.cluster import Clusterer
from app.features.news.cluster_events import independence
from app.shared.enums import NewsEventState, SourceKind
from tests.news_cluster.cluster_fakes import (
    NOW,
    _candidate,
    _Embedder,
    _events,
    _source,
    _unit,
    vec,
)


async def test_syndication_does_not_count_as_confirmation(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """Пять зеркал одного текста — один голос, а не пять."""
    del qdrant
    body = "OpenAI released the o5 reasoning model today with API access for developers."
    for index in range(3):
        feed = await _source(session, domain=f"m{index}.com", org=f"Mirror {index}")
        await _candidate(
            session,
            feed,
            title=f"OpenAI releases o5 reasoning model {index}",
            summary=body,
            at=NOW + timedelta(minutes=index),
        )

    table = {
        f"OpenAI releases o5 reasoning model {index}": vec(1.0, index * 0.02) for index in range(3)
    }
    await Clusterer(session, _Embedder(table)).run()

    stored = (await _events(session))[0]
    assert stored.members_count == 3
    assert stored.independent_orgs == 1, "перепечатки не добавляют голосов"
    assert stored.corroborated_at is None
    assert independence(stored) == {"Mirror 0": 1}


async def test_an_official_announcement_is_marked(session: AsyncSession, qdrant: None) -> None:
    """Компания о себе — первоисточник; издание таким не станет никогда."""
    del qdrant
    feed = await _source(
        session,
        domain="openai.com",
        org="OpenAI",
        tier=1,
        kind=SourceKind.OFFICIAL,
    )
    await _candidate(session, feed, title="OpenAI releases o5 reasoning model")

    table = {"OpenAI releases o5 reasoning model": vec(1.0, 0.0)}
    await Clusterer(session, _Embedder(table)).run()

    stored = (await _events(session))[0]
    assert stored.has_official
    assert stored.best_tier == 1
    assert stored.state is NewsEventState.TRACKING


async def test_rejected_candidates_never_reach_the_embedder(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """Дорогое считается только для выживших — в этом весь порядок шагов."""
    del qdrant
    feed = await _source(session, domain="e.com", org="E")
    await _candidate(session, feed, title="Best vacuum cleaners of the year")
    await _candidate(session, feed, title="Cheap flights to Lisbon this winter")

    embedder = _Embedder({})
    report = await Clusterer(session, embedder).run()

    assert report.rejected == 2
    assert report.embedded == 0
    assert embedder.calls == 0, "ни одного обращения к провайдеру"


async def test_the_centroid_moves_toward_the_primary_source(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """Событие — это то, что сказал знающий, а не то, как это переписали.

    Проверяется и то, что пересчитанный центроид доезжает до Qdrant: поиск
    идёт по нему, а не по колонке в базе, и обновив одну базу, мы пересчитали
    бы центроид впустую.
    """
    del qdrant
    official = await _source(
        session,
        domain="openai.com",
        org="OpenAI",
        tier=1,
        kind=SourceKind.OFFICIAL,
    )
    retelling = await _source(session, domain="blog.com", org="Blog", tier=3)
    await _candidate(session, official, title="OpenAI releases o5 reasoning model")
    await _candidate(
        session,
        retelling,
        title="OpenAI has a new o5 model out",
        at=NOW + timedelta(minutes=5),
    )

    table = {
        "OpenAI releases o5 reasoning model": vec(1.0, 0.0),
        "OpenAI has a new o5 model out": vec(0.9, 0.436),
    }
    await Clusterer(session, _Embedder(table)).run()

    stored = (await _events(session))[0]
    assert stored.members_count == 2
    assert stored.centroid is not None
    assert stored.centroid[1] < 0.436 / 2, "первоисточник тянет сильнее пересказа"

    point = await vectors.get_qdrant().retrieve(
        collection_name=vectors.NEWS_EVENTS_COLLECTION,
        ids=[str(stored.id)],
        with_vectors=True,
    )
    # Сравниваются направления, а не числа: коллекция косинусная, и Qdrant
    # хранит векторы приведёнными к единичной длине.
    assert _unit(point[0].vector) == pytest.approx(_unit(stored.centroid), abs=1e-6)
