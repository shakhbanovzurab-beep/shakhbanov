"""Пауза перед повторным письмом: проваленное событие не пишется каждым прогоном."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.draft_models import NewsDraft
from app.features.news.models import NewsEvent
from app.features.news.rewrite import FIRST_PAUSE, MAX_PAUSE, step_back
from app.shared.enums import NewsDraftState, NewsEventState

NOW = datetime.now(UTC).replace(microsecond=0)


async def _failed(session: AsyncSession, drafts: int) -> NewsEvent:
    """Событие, у которого столько-то проваленных черновиков."""
    event = NewsEvent(
        title="NVIDIA opens Vera Rubin",
        topic="chips",
        state=NewsEventState.WRITING,
        first_seen_at=NOW,
        event_at=NOW,
    )
    session.add(event)
    await session.flush()
    for version in range(1, drafts + 1):
        session.add(
            NewsDraft(
                event_id=event.id,
                version=version,
                state=NewsDraftState.FAILED,
                model="x-ai/grok-4.20",
                prompt_version="test",
            ),
        )
    await session.flush()
    return event


@pytest.mark.parametrize(
    ("drafts", "pause"),
    [(1, FIRST_PAUSE), (2, 2 * FIRST_PAUSE), (3, 4 * FIRST_PAUSE), (10, MAX_PAUSE)],
)
async def test_each_failure_doubles_the_pause(
    session: AsyncSession,
    drafts: int,
    pause: timedelta,
) -> None:
    """Замер 12 октября: без паузы событие писалось бы каждые пять минут."""
    event = await _failed(session, drafts)

    await step_back(session, event, NOW)

    assert event.state is NewsEventState.HELD
    assert event.hold_until == NOW + pause
