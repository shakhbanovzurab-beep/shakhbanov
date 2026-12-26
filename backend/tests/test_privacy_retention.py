"""Сроки хранения из политики сайта исполняются, а не только обещаются.

Проверяется против настоящего PostgreSQL: правило — это `DELETE … WHERE`, и
его смысл в том, какие строки СУБД сочтёт устаревшими, а не в том, как
выглядит запрос.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.events.models import BehaviorEvent
from app.features.feedback.models import FeedbackMessage
from app.features.privacy.retention import RULES, purge
from app.shared.enums import EventType

NOW = datetime(2026, 10, 8, 12, 0, tzinfo=UTC)


def question(created: datetime) -> FeedbackMessage:
    """Обращение из формы «Есть вопрос», полученное в момент `created`."""
    return FeedbackMessage(
        name="Читатель",
        email="reader@example.com",
        body="Вопрос",
        consented_at=created,
        policy_revision="2026-10-08",
        created_at=created,
    )


def reading(occurred: datetime) -> BehaviorEvent:
    """Событие чтения гостя."""
    return BehaviorEvent(occurred_at=occurred, event_type=EventType.POST_VIEW, anonymous_id="guest")


async def count(session: AsyncSession, table: type[FeedbackMessage] | type[BehaviorEvent]) -> int:
    return int(await session.scalar(select(func.count()).select_from(table)) or 0)


async def test_old_rows_go_and_fresh_rows_stay(session: AsyncSession) -> None:
    """Обращение и история чтения старше года удаляются, свежие остаются."""
    old, fresh = NOW - timedelta(days=366), NOW - timedelta(days=364)
    session.add_all([question(old), question(fresh), reading(old), reading(fresh)])
    await session.flush()

    removed = await purge(session, NOW)

    assert removed["feedback_messages"] == 1
    assert removed["behavior_events"] == 1
    assert await count(session, FeedbackMessage) == 1
    assert await count(session, BehaviorEvent) == 1


async def test_every_rule_names_a_period() -> None:
    """У каждого правила положительный срок: нулевой стёр бы данные в день записи."""
    assert RULES
    assert all(rule.keep > timedelta(0) and rule.stamps for rule in RULES)
