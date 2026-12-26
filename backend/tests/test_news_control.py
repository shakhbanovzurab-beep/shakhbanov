"""Ручное вмешательство и замок на прогон.

Машина решает по числам, и числа иногда ошибаются. Без ручек человеку остаётся
единственный рычаг — общий выключатель, то есть остановка всего из-за одной
неудачной заметки.
"""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.features.news.control import Control
from app.features.news.draft_models import NewsPublication
from app.features.news.locking import only_one
from app.features.news.models import NewsDecisionLog, NewsEvent
from app.features.news.source_models import NewsSource, NewsSourceTrust
from app.features.users.models import User
from app.shared.enums import NewsDecision, NewsEventState, SourceKind
from tests.conftest import as_user

NOW = datetime(2026, 9, 15, 12, 0, tzinfo=UTC)


async def _event(session: AsyncSession, *, published: bool = False) -> NewsEvent:
    """Событие, при желании уже выпущенное."""
    event = NewsEvent(
        title="Anthropic releases Claude Opus 5",
        topic="llm",
        state=NewsEventState.PUBLISHED if published else NewsEventState.READY,
        first_seen_at=NOW,
        event_at=NOW,
        score={"total": 0.7},
    )
    session.add(event)
    await session.flush()
    if published:
        session.add(
            NewsPublication(
                event_id=event.id,
                ru_path="content/posts/x.md",
                published_at=NOW,
            ),
        )
        await session.flush()
    return event


async def _source(session: AsyncSession) -> NewsSource:
    """Источник с доверием."""
    source = NewsSource(
        domain="example.com",
        name="Example",
        kind=SourceKind.MEDIA,
        tier=2,
        org="Example",
        language="en",
        topics=["ai"],
        trust=NewsSourceTrust(authority=0.8),
    )
    session.add(source)
    await session.flush()
    return source


async def test_a_human_can_close_an_event(session: AsyncSession, editor: User) -> None:
    """Причина обязательна и хранится.

    Через месяц вопрос «почему эта новость не вышла» задают одинаково и к
    машинному отказу, и к человеческому.
    """
    event = await _event(session)
    await Control(session).reject(event.id, editor, "перепечатка вчерашнего")
    await session.flush()

    assert event.state is NewsEventState.REJECTED
    assert event.reject_reason == "перепечатка вчерашнего"

    log = await session.scalar(select(NewsDecisionLog))
    assert log is not None
    assert log.decision is NewsDecision.REJECT
    assert log.actor == str(editor.id), "решение руками отличается от машинного"


async def test_a_retracted_article_is_marked_not_deleted(
    session: AsyncSession,
    editor: User,
) -> None:
    """Удалить статью значит лишить читателя возможности узнать об ошибке."""
    event = await _event(session, published=True)
    await Control(session).retract(event.id, editor, "источник отозвал сообщение")
    await session.flush()

    publication = await session.scalar(select(NewsPublication))
    assert publication is not None
    assert publication.retracted_at is not None
    assert publication.ru_path == "content/posts/x.md", "файл на месте"
    assert event.state is NewsEventState.UPDATING


async def test_retracting_what_was_not_published_is_refused(
    session: AsyncSession,
    editor: User,
) -> None:
    event = await _event(session)
    with pytest.raises(NotFoundError):
        await Control(session).retract(event.id, editor, "причина")


async def test_a_source_can_be_closed_and_returned(
    session: AsyncSession,
    editor: User,
) -> None:
    """Не удаление: строка остаётся, причина видна, решение пересматриваемо.

    Удалённый источник вернулся бы со следующим посевом, а закрытый — нет.
    """
    source = await _source(session)
    control = Control(session)

    await control.blacklist(source.id, editor, "раз за разом выдумывает")
    await session.flush()
    trust = await session.get(NewsSourceTrust, source.id)
    assert trust is not None
    assert trust.blacklisted_at is not None
    assert trust.score == 0.0, "закрытому источнику доверия нет"

    await control.restore(source.id, editor)
    await session.flush()
    assert trust.blacklisted_at is None


async def test_the_endpoints_are_closed_to_readers(
    session: AsyncSession,
    client: AsyncClient,
    author: User,
) -> None:
    """Вмешиваться вправе редакция, а не любой вошедший."""
    event = await _event(session)
    await session.flush()

    answer = await client.post(
        f"/api/v1/admin/news/events/{event.id}/reject",
        json={"reason": "нипочему"},
        headers=as_user(author),
    )
    assert answer.status_code == HTTPStatus.FORBIDDEN


async def test_a_reason_is_required(
    session: AsyncSession,
    client: AsyncClient,
    editor: User,
) -> None:
    """Вмешательство без причины — это вмешательство, о котором никто не узнает."""
    event = await _event(session)
    await session.flush()

    answer = await client.post(
        f"/api/v1/admin/news/events/{event.id}/reject",
        json={"reason": ""},
        headers=as_user(editor),
    )
    assert answer.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


async def test_two_runs_do_not_go_at_once() -> None:
    """Прогон, не успевший закончиться к следующему сроку, встретит свою копию.

    Для выпуска это второй коммит об одном событии: уникальность по событию
    спасёт от второй строки в базе, но два процесса, одновременно прошедшие
    проверку «публикации ещё нет», успеют сделать два коммита.
    """
    seen: list[bool] = []

    async def run() -> None:
        async with only_one("test-job", ttl=5) as mine:
            seen.append(mine)
            if mine:
                await asyncio.sleep(0.05)

    await asyncio.gather(run(), run())

    assert sorted(seen) == [False, True], "внутрь пустили ровно одного"


async def test_the_lock_is_released_after_the_run() -> None:
    """Иначе задача заблокировала бы себя до истечения срока."""
    async with only_one("test-release", ttl=5) as first:
        assert first
    async with only_one("test-release", ttl=5) as second:
        assert second
