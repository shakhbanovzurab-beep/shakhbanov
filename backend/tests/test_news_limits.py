"""Предохранители, опровержение и ежедневный отчёт.

Автономная система без потолка — это не автономная система, а авария,
отложенная до первой ошибки в отборе. Здесь проверяется, что потолки есть и
что они срабатывают раньше, чем случится беда.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.news import jobs
from app.features.news.draft_models import NewsDraft, NewsPublication
from app.features.news.limits import Budget, allowance, budget, ready_events, spend
from app.features.news.models import NewsCandidate, NewsEvent, NewsEventMember
from app.features.news.monitor import Monitor, looks_retracted
from app.features.news.report import collect
from app.features.news.source_models import NewsFeed, NewsSource, NewsSourceTrust
from app.shared.enums import FeedKind, NewsDraftState, NewsEventState, SourceKind

# Отсчёт от текущего часа, а не от календарной даты: предохранители считают
# расход и выпуск за сутки от настоящего `now()`, и зашитое число превращает
# тест в бомбу замедленного действия — он падает через неделю после написания,
# ничего не сломав в самой машине.
NOW = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)


def _budget(spent: float = 0.0, published: int = 0) -> Budget:
    """Расход и выпуск за сутки."""
    return Budget(spent_usd=spent, published=published)


def test_a_normal_day_allows_everything() -> None:
    permit = allowance(_budget(spent=0.5, published=1))
    assert permit.may_write
    assert permit.may_publish
    assert not permit.official_only
    assert permit.reason is None


def test_the_daily_quota_stops_publishing_but_not_writing() -> None:
    """Написанное не пропадает: оно останется готовым и выйдет завтра."""
    permit = allowance(_budget(published=settings.news_daily_posts))
    assert permit.may_write
    assert not permit.may_publish
    assert permit.reason is not None


def test_overspending_leaves_only_primary_sources() -> None:
    permit = allowance(_budget(spent=settings.news_daily_budget_usd))
    assert permit.official_only
    assert permit.may_write


def test_double_overspending_halts_the_machine() -> None:
    """Это уже не перерасход, а поломка, и работать дальше нельзя."""
    permit = allowance(_budget(spent=2 * settings.news_daily_budget_usd))
    assert permit.halted
    assert not permit.may_write
    assert not permit.may_publish


def test_the_cost_is_taken_from_the_provider_not_guessed() -> None:
    """Цены меняются, а счёт приходит по факту."""
    draft = NewsDraft(model="x", prompt_version="v", cost_usd=0.0)
    spend(draft, 0.0123)
    spend(draft, 0.0077)
    assert draft.cost_usd == pytest.approx(0.02)


async def _source(session: AsyncSession, *, domain: str, tier: int = 1) -> NewsFeed:
    """Источник с лентой."""
    source = NewsSource(
        domain=domain,
        name=domain,
        kind=SourceKind.MEDIA,
        tier=tier,
        org=domain,
        language="en",
        topics=["ai"],
        trust=NewsSourceTrust(authority=0.9),
    )
    feed = NewsFeed(source=source, kind=FeedKind.RSS, url=f"https://{domain}/feed")
    session.add(feed)
    await session.flush()
    return feed


async def _published(session: AsyncSession, *, at: datetime = NOW) -> NewsEvent:
    """Выпущенное событие с публикацией."""
    event = NewsEvent(
        title="Anthropic releases Claude Opus 5",
        topic="llm",
        state=NewsEventState.PUBLISHED,
        first_seen_at=at,
        event_at=at,
    )
    session.add(event)
    await session.flush()
    session.add(
        NewsPublication(
            event_id=event.id,
            ru_path="content/posts/x.md",
            published_at=at,
        ),
    )
    await session.flush()
    return event


async def test_the_budget_is_counted_from_what_happened(session: AsyncSession) -> None:
    """Потраченное записано в черновиках, выпущенное — в публикациях."""
    await _published(session)
    event = await session.scalar(select(NewsEvent))
    assert event is not None
    session.add(
        NewsDraft(
            event_id=event.id,
            version=1,
            state=NewsDraftState.READY,
            model="x-ai/grok-4.20",
            prompt_version="v",
            cost_usd=0.07,
        ),
    )
    await session.flush()

    spent = await budget(session)

    assert spent.spent_usd == pytest.approx(0.07)
    assert spent.published == 1


async def test_yesterday_does_not_count_against_today(session: AsyncSession) -> None:
    """Окно на сутках: вчерашний расход сегодня не мешает."""
    await _published(session, at=NOW - timedelta(days=2))
    spent = await budget(session)
    assert spent.published == 0


@pytest.mark.parametrize(
    "text",
    [
        "Reuters retracted the story about the acquisition",
        "Издание опровергает сообщение о сделке",
        "The report was withdrawn by the publisher",
    ],
)
def test_a_retraction_is_recognised(text: str) -> None:
    assert looks_retracted(text)


@pytest.mark.parametrize(
    "text",
    [
        "Anthropic уточняет условия для корпоративных клиентов",
        "The company added details about pricing",
        "Обновление: появились новые подробности",
    ],
)
def test_a_clarification_is_not_a_retraction(text: str) -> None:
    """Спутать уточнение с опровержением значит снять верную статью."""
    assert not looks_retracted(text)


async def test_a_retraction_marks_the_publication(session: AsyncSession) -> None:
    """Статья не удаляется: тихое удаление хуже самой ошибки."""
    event = await _published(session)
    feed = await _source(session, domain="reuters.com", tier=1)
    candidate = NewsCandidate(
        feed_id=feed.id,
        source_id=feed.source_id,
        url="https://reuters.com/x",
        url_hash="r" * 64,
        title="Reuters retracted its report on the acquisition",
        summary="The story was withdrawn.",
        first_seen_at=NOW,
        published_at=NOW,
        text_hash="t" * 64,
    )
    session.add(candidate)
    await session.flush()
    session.add(NewsEventMember(event_id=event.id, candidate_id=candidate.id, role="corroborating"))
    await session.flush()

    report = await Monitor(session).run(now=NOW)

    assert report.retracted == 1
    stored = await session.scalar(select(NewsPublication))
    assert stored is not None
    assert stored.retracted_at is not None
    assert "retracted" in (stored.retraction_reason or "").lower()

    refreshed = await session.get(NewsEvent, event.id)
    assert refreshed is not None
    assert refreshed.state is NewsEventState.UPDATING


async def test_a_retraction_from_a_weak_source_is_not_believed(
    session: AsyncSession,
) -> None:
    """«Опровергают» в блоге без имени — повод посмотреть, а не снять материал."""
    event = await _published(session)
    feed = await _source(session, domain="blog.example", tier=3)
    candidate = NewsCandidate(
        feed_id=feed.id,
        source_id=feed.source_id,
        url="https://blog.example/x",
        url_hash="b" * 64,
        title="Кто-то опровергает новость",
        summary="Без подробностей.",
        first_seen_at=NOW,
        published_at=NOW,
        text_hash="s" * 64,
    )
    session.add(candidate)
    await session.flush()
    session.add(NewsEventMember(event_id=event.id, candidate_id=candidate.id, role="corroborating"))
    await session.flush()

    report = await Monitor(session).run(now=NOW)

    assert report.retracted == 0
    stored = await session.scalar(select(NewsPublication))
    assert stored is not None
    assert stored.retracted_at is None


async def test_watching_stops_after_three_days(session: AsyncSession) -> None:
    """Опровержение, не появившееся за трое суток, почти наверняка не появится."""
    await _published(session, at=NOW - timedelta(days=4))
    report = await Monitor(session).run(now=NOW)
    assert report.watched == 0


async def test_the_report_says_where_it_broke(session: AsyncSession) -> None:
    """«Ноль публикаций» без причины заставляет искать руками."""
    empty = await collect(session, NOW)
    assert empty.stalled == "обнаружение: ни одной находки"
    assert "машина встала" in empty.as_text()


async def test_a_working_day_reports_no_stall(session: AsyncSession) -> None:
    event = await _published(session)
    feed = await _source(session, domain="e.com")
    session.add(
        NewsCandidate(
            feed_id=feed.id,
            source_id=feed.source_id,
            url="https://e.com/x",
            url_hash="c" * 64,
            title="Заметка",
            first_seen_at=NOW,
            text_hash="h" * 64,
        ),
    )
    await session.flush()

    daily = await collect(session, NOW)

    assert daily.candidates == 1
    assert daily.events == 1
    assert daily.published == 1
    assert daily.stalled == "оценка: события есть, решений нет"
    assert str(event.id)


async def test_the_queue_of_unwritten_events_is_visible(session: AsyncSession) -> None:
    """Очередь, растущая день за днём, видна раньше, чем перерасход."""
    session.add(
        NewsEvent(
            title="x",
            topic="ai",
            state=NewsEventState.READY,
            first_seen_at=NOW,
        ),
    )
    await session.flush()
    assert await ready_events(session) == 1


async def test_every_task_is_silent_while_the_machine_is_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Расписание попадает в прод вместе с кодом.

    Без выключателя первый же выкат запустил бы автономную публикацию — без
    того, чтобы человек когда-либо сказал «пуск». Проверка стоит в каждой
    задаче, а не в одной: задача, забывшая спросить, работала бы в одиночку и
    обнаружилась бы по счёту.
    """
    monkeypatch.setattr(settings, "news_enabled", False)
    tasks = (
        jobs.discover,
        jobs.radar,
        jobs.ingest,
        jobs.cluster,
        jobs.judge,
        jobs.write,
        jobs.monitor,
        jobs.daily,
    )
    for task in tasks:
        answer = await task()
        assert answer == {"skipped": "машина выключена"}, task.task_name


def test_the_machine_is_off_by_default() -> None:
    """Решение включить принимает человек, а не выкат."""
    assert settings.news_enabled is False
