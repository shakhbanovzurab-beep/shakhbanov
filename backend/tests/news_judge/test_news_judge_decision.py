"""Оценка событий: решение — писать, отклонить или отложить."""

from datetime import timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.entity_models import NewsEntity
from app.features.news.judge import Judge
from app.features.news.models import NewsDecisionLog, NewsEvent
from app.shared.enums import NewsDecision, NewsEntityKind, NewsEventState, SourceKind
from tests.news_judge.judge_fakes import NOW, _answer, _event, _page, _source, _World


async def test_an_official_launch_is_decided_to_publish(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """Этап оценки целиком: текст, разбор, числа, решение."""
    del qdrant
    official = await _source(
        session,
        domain="anthropic.com",
        org="Anthropic",
        tier=1,
        kind=SourceKind.OFFICIAL,
        authority=0.95,
    )
    event = await _event(
        session,
        members=[(official, "/news/opus-5")],
        official=True,
        tier=1,
        at=NOW - timedelta(hours=2),
    )
    session.add(
        NewsEntity(
            kind=NewsEntityKind.ORG,
            name="Anthropic",
            aliases=["anthropic"],
            importance=0.95,
        ),
    )
    await session.flush()

    world = _World({"/news/opus-5": _page("Anthropic releases Claude Opus 5")}, _answer())
    async with httpx.AsyncClient(transport=world) as client:
        report = await Judge(session, client).run()

    assert report.triaged == 1
    assert report.published == 1

    stored = await session.get(NewsEvent, event.id)
    assert stored is not None
    assert stored.state is NewsEventState.READY
    assert stored.gist == "Anthropic выпустила Claude Opus 5."
    assert stored.confidence > 0

    log = await session.scalar(select(NewsDecisionLog))
    assert log is not None
    assert log.decision is NewsDecision.PUBLISH
    assert log.reason == "official_source"
    assert log.score_snapshot["total"] > 0
    assert log.actor == "machine"


async def test_an_advertisement_is_rejected_and_the_reason_is_kept(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """Вопрос «почему эта новость не вышла» задают именно про отказы."""
    del qdrant
    feed = await _source(session, domain="example.com", org="Example", tier=1)
    event = await _event(session, members=[(feed, "/news/x")], tier=1)

    world = _World(
        {"/news/x": _page("Disrupt 2026")},
        _answer(kind="not_news", new_facts=[], impact=0.0),
    )
    async with httpx.AsyncClient(transport=world) as client:
        await Judge(session, client).run()

    stored = await session.get(NewsEvent, event.id)
    assert stored is not None
    assert stored.state is NewsEventState.REJECTED

    log = await session.scalar(select(NewsDecisionLog))
    assert log is not None
    assert log.decision is NewsDecision.REJECT
    assert log.reason == "not_news"


async def test_a_fresh_single_voice_is_held_with_a_deadline(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """Событие ждёт подтверждений и возвращается, а не пропадает.

    Голос один: при двух независимых организациях окно закрывается досрочно
    (решение владельца 12 октября), и ждать было бы нечего.
    """
    del qdrant
    first = await _source(session, domain="example.com", org="Example", tier=1)
    event = await _event(
        session,
        members=[(first, "/news/x")],
        orgs=1,
        tier=1,
        at=NOW,
    )

    world = _World({"/news/x": _page("Something happened")}, _answer())
    async with httpx.AsyncClient(transport=world) as client:
        report = await Judge(session, client).run()

    assert report.held == 1
    stored = await session.get(NewsEvent, event.id)
    assert stored is not None
    assert stored.state is NewsEventState.HELD
    assert stored.hold_until is not None


async def test_novelty_is_measured_against_what_we_chose_to_write(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """Повод молчать — собственная статья, а не чужая заметка о той же теме.

    Первая редакция мерила расстояние до ближайшего события вообще и на живом
    потоке отвергала тринадцать событий из девятнадцати: кластеризация нарочно
    держит похожие, но разные события врозь, поэтому близкий сосед есть у
    каждого.
    """
    del qdrant
    neighbour = await _source(session, domain="near.com", org="Near", tier=1)
    twin = await _event(session, members=[(neighbour, "/news/twin")], tier=1)
    twin.centroid = [1.0, 0.0, 0.0]
    twin.state = NewsEventState.TRACKING

    feed = await _source(session, domain="anthropic.com", org="Anthropic", tier=1)
    event = await _event(session, members=[(feed, "/news/x")], official=True, tier=1)
    event.centroid = [1.0, 0.0, 0.0]
    await session.flush()

    judge = Judge(session)
    assert await judge._novelty(event) == 1.0, "сосед в отслеживании не мешает"

    twin.state = NewsEventState.READY
    await session.flush()
    assert await judge._novelty(event) == 0.0, "собственная статья мешает"


async def test_an_official_post_still_has_to_clear_the_bar(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """«Одного официального достаточно» — про свидетеля, а не про важность.

    Корпоративный блог публикует и рекламу, и без порога значимости она
    уезжала бы в публикацию по праву первоисточника.
    """
    del qdrant
    feed = await _source(
        session,
        domain="vendor.com",
        org="Vendor",
        tier=1,
        kind=SourceKind.OFFICIAL,
        authority=0.95,
    )
    event = await _event(
        session,
        members=[(feed, "/news/x")],
        official=True,
        tier=1,
        at=NOW - timedelta(hours=2),
    )

    world = _World(
        {"/news/x": _page("A small interface change")},
        _answer(impact=0.1, new_facts=["Кнопка переехала"]),
    )
    async with httpx.AsyncClient(transport=world) as client:
        report = await Judge(session, client).run()

    assert report.published == 0, "мелочь из блога не новость"
    stored = await session.get(NewsEvent, event.id)
    assert stored is not None
    assert stored.state is not NewsEventState.READY


async def test_a_date_out_of_thin_air_is_ignored(
    session: AsyncSession,
    qdrant: None,
) -> None:
    """Модель охотно достаёт дату из своих знаний, когда в тексте её нет.

    Одна такая дата обнуляет свежесть и хоронит настоящую новость, поэтому
    принимается только та, что согласуется с уже известной.
    """
    del qdrant
    feed = await _source(session, domain="anthropic.com", org="Anthropic", tier=1)
    event = await _event(
        session,
        members=[(feed, "/news/x")],
        official=True,
        tier=1,
        at=NOW - timedelta(hours=1),
    )
    known = event.event_at

    world = _World(
        {"/news/x": _page("Anthropic releases Claude Opus 5")},
        _answer(event_date="2023-11-03"),
    )
    async with httpx.AsyncClient(transport=world) as client:
        await Judge(session, client).run()

    stored = await session.get(NewsEvent, event.id)
    assert stored is not None
    assert stored.event_at == known, "дата из чужих знаний не принята"
