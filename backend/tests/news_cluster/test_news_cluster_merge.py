"""Сборка событий: что сливается в одно событие, а что остаётся порознь."""

from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.cluster import Clusterer
from app.features.news.cluster_events import CORROBORATING, PRIMARY
from tests.news_cluster.cluster_fakes import NOW, _candidate, _Embedder, _events, _source, vec


async def test_two_outlets_on_one_event_become_one(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """То, ради чего этап существует: событие, а не две статьи о нём."""
    del qdrant
    first = await _source(session, domain="a.com", org="A")
    second = await _source(session, domain="b.com", org="B")
    await _candidate(session, first, title="Z.ai eyes new $5b fundraising round")
    await _candidate(session, second, title="Z.ai shares tumble after $5b fundraising")

    table = {
        "Z.ai eyes new $5b fundraising round": vec(1.0, 0.0),
        "Z.ai shares tumble after $5b fundraising": vec(0.95, 0.31),
    }
    report = await Clusterer(session, _Embedder(table)).run()

    assert report.embedded == 2
    assert report.events_created == 1
    assert report.merged == 1

    assert len(await _events(session)) == 1


async def test_the_earliest_report_becomes_the_primary(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """Первоисточник — тот, кто сказал раньше, а не тот, кого мы увидели."""
    del qdrant
    late = await _source(session, domain="late.com", org="Late")
    early = await _source(session, domain="early.com", org="Early")
    await _candidate(session, late, title="Z.ai raises five billion dollars", at=NOW)
    await _candidate(
        session,
        early,
        title="Z.ai confirms a five billion round",
        at=NOW - timedelta(hours=2),
    )

    table = {
        "Z.ai raises five billion dollars": vec(1.0, 0.0),
        "Z.ai confirms a five billion round": vec(0.97, 0.24),
    }
    await Clusterer(session, _Embedder(table)).run()

    stored = (await _events(session))[0]
    roles = {member.candidate.source.org: member.role for member in stored.members}
    assert roles == {"Early": PRIMARY, "Late": CORROBORATING}


async def test_two_papers_of_one_publisher_do_not_merge(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """Подтверждать себя нельзя.

    Замер: две разные статьи arXiv про облегчённое слияние поляризационных
    данных дают косинус 0.936, две про предиктивное управление — 0.946. Любой
    порог, пропускающий настоящее повторение, пропустит и их, поэтому внутри
    организации требуется совпадение текста, а не близость.
    """
    del qdrant
    feed = await _source(session, domain="arxiv.org", org="arXiv", tier=2)
    await _candidate(
        session,
        feed,
        title="LG-PF Lightweight Confidence-Guided Polarization Fusion",
        summary="A lightweight neural network fuses RGB and polarization cues for depth.",
    )
    await _candidate(
        session,
        feed,
        title="LGFN Lightweight Gated RGB-Polarization Fusion",
        summary="A gated lightweight neural model fuses RGB and polarization cues.",
    )

    table = {
        "LG-PF Lightweight Confidence-Guided Polarization Fusion": vec(1.0, 0.0),
        "LGFN Lightweight Gated RGB-Polarization Fusion": vec(0.998, 0.063),
    }
    report = await Clusterer(session, _Embedder(table)).run()

    assert report.events_created == 2, "две статьи одного издателя — две новости"
    assert report.merged == 0


async def test_a_reprint_by_one_publisher_does_merge(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """Исключение из правила выше: тот же текст под другим адресом."""
    del qdrant
    feed = await _source(session, domain="wire.com", org="Wire")
    body = "OpenAI released the o5 reasoning model today with API access for developers."
    await _candidate(session, feed, title="OpenAI releases o5", summary=body)
    await _candidate(session, feed, title="OpenAI releases o5 model", summary=body)

    table = {
        "OpenAI releases o5": vec(1.0, 0.0),
        "OpenAI releases o5 model": vec(0.999, 0.045),
    }
    report = await Clusterer(session, _Embedder(table)).run()

    assert report.events_created == 1
    assert report.syndication == 1, "перепечатка — не подтверждение"


async def test_similar_texts_about_different_actors_stay_apart(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """Главный замер модуля.

    «OpenAI releases o5 reasoning model» и «Anthropic releases Claude Opus 5»
    дают косинус 0.865 — выше, чем настоящая пара об одном событии (0.852).
    Тексты похожи, события разные, и различают их только имена.
    """
    del qdrant
    first = await _source(session, domain="a.com", org="A")
    second = await _source(session, domain="b.com", org="B")
    await _candidate(session, first, title="OpenAI releases o5 reasoning model")
    await _candidate(session, second, title="Anthropic releases Claude Opus 5")

    table = {
        "OpenAI releases o5 reasoning model": vec(1.0, 0.0),
        "Anthropic releases Claude Opus 5": vec(0.865, 0.502),
    }
    report = await Clusterer(session, _Embedder(table)).run()

    assert report.events_created == 2
    assert report.merged == 0
