"""Ежедневный отчёт: что машина сделала за сутки.

Отчёт существует не для отчётности. Автономная система, о которой ничего не
слышно, выглядит работающей ровно до того дня, когда выяснится, что она стоит
неделю. Поэтому сообщение приходит каждый день — и в день, когда машина
ничего не выпустила, тоже: молчание должно быть объяснённым.

Числа выбраны так, чтобы по ним было видно **где** сломалось, а не только
что. Ноль находок — сеть или ленты. Находки есть, событий нет — сборка.
События есть, решений нет — оценка. Решения есть, публикаций нет — письмо или
предохранитель.

**Отдельная строка — написанное, но не выпущенное.** Выпуск идёт командой с
хоста, а не задачей расписания (у воркера нет ни репозитория, ни git), и
написанное ждёт человека. Без этой строки ожидание было бы неотличимо от
поломки письма: числа те же, а делать нужно разное.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import InstrumentedAttribute

from app.core.config import settings
from app.core.logging import get_logger
from app.core.telegram import deliver
from app.features.news.draft_models import NewsDraft, NewsPublication
from app.features.news.limits import Budget, budget, ready_events
from app.features.news.models import NewsCandidate, NewsDecisionLog, NewsEvent
from app.features.news.radar import radar_day
from app.features.news.source_models import NewsFeed
from app.shared.enums import NewsDecision, NewsDraftState

log = get_logger(__name__)

#: Окно отчёта.
WINDOW: Final = timedelta(hours=24)


@dataclass(frozen=True, slots=True)
class Daily:
    """Сутки работы машины в числах."""

    candidates: int
    events: int
    decisions: dict[str, int]
    published: int
    retracted: int
    waiting: int
    #: Написано и проверено, но не выпущено. Ждёт команды человека.
    unreleased: int
    broken_feeds: int
    spent: Budget
    #: Расход поискового радара — у него свой дневной предел.
    radar_usd: float = 0.0
    #: Домены, которые назвал радар, но которых нет в реестре: кандидаты в
    #: реестр. Заводит их человек миграцией, а не машина.
    radar_unknown: dict[str, int] = field(default_factory=dict)

    @property
    def stalled(self) -> str | None:
        """На каком шаге машина встала, если встала.

        Проверяется по порядку конвейера: первый шаг, после которого ничего
        не осталось, и есть место поломки. Без этого отчёт сообщал бы «ноль
        публикаций», а искать причину пришлось бы руками.
        """
        if not self.candidates:
            return "обнаружение: ни одной находки"
        if not self.events:
            return "сборка: находки есть, событий нет"
        if not self.decisions:
            return "оценка: события есть, решений нет"
        return None

    def as_text(self) -> str:
        """Отчёт в том виде, в каком его читает человек."""
        lines = [
            "Новостная машина за сутки:",
            f"• найдено: {self.candidates}",
            f"• событий: {self.events}",
            f"• решений: {self._decisions_line()}",
            f"• выпущено: {self.published} из {self.spent.as_dict()['posts_limit']}",
            f"• ждёт письма: {self.waiting}",
            f"• потрачено: ${self.spent.spent_usd:.2f}",
        ]
        if self.unreleased:
            lines.append(
                f"• готово к выпуску: {self.unreleased} — "
                f"deploy/scripts/news.sh publish --limit {self.unreleased}",
            )
        if self.retracted:
            lines.append(f"• отозвано: {self.retracted} — требует внимания")
        if self.broken_feeds:
            lines.append(f"• отключённых лент: {self.broken_feeds}")
        if self.radar_usd:
            lines.append(f"• радар: ${self.radar_usd:.2f} из ${settings.news_radar_daily_usd:.2f}")
        if self.radar_unknown:
            hosts = ", ".join(f"{host} ×{n}" for host, n in list(self.radar_unknown.items())[:8])
            lines.append(f"• радар нашёл вне реестра: {hosts}")
        if self.stalled:
            lines.append(f"⚠ машина встала — {self.stalled}")
        return "\n".join(lines)

    def _decisions_line(self) -> str:
        """Решения одной строкой, в порядке от лучшего к худшему."""
        order = (NewsDecision.PUBLISH, NewsDecision.UPDATE, NewsDecision.HOLD, NewsDecision.REJECT)
        parts = [
            f"{item.value} {self.decisions[item.value]}"
            for item in order
            if self.decisions.get(item.value)
        ]
        return ", ".join(parts) or "нет"


async def collect(session: AsyncSession, now: datetime | None = None) -> Daily:
    """Собирает сутки работы в числа."""
    moment = now or datetime.now(UTC)
    since = moment - WINDOW

    async def since_then(column: InstrumentedAttribute[datetime]) -> int:
        """Сколько строк таблицы попало в окно отчёта."""
        stmt = select(func.count()).select_from(column.parent).where(column >= since)
        return int(await session.scalar(stmt) or 0)

    decisions = {
        state.value: number
        for state, number in (
            await session.execute(
                select(NewsDecisionLog.decision, func.count())
                .where(NewsDecisionLog.created_at >= since)
                .group_by(NewsDecisionLog.decision),
            )
        ).all()
    }
    broken = int(
        await session.scalar(
            select(func.count()).select_from(NewsFeed).where(NewsFeed.enabled.is_(False)),
        )
        or 0,
    )
    retracted = int(
        await session.scalar(
            select(func.count())
            .select_from(NewsPublication)
            .where(NewsPublication.retracted_at >= since),
        )
        or 0,
    )
    unreleased = int(
        await session.scalar(
            select(func.count())
            .select_from(NewsDraft)
            .where(NewsDraft.state == NewsDraftState.READY),
        )
        or 0,
    )
    radar_usd, radar_unknown = await radar_day(session, since)
    return Daily(
        candidates=await since_then(NewsCandidate.first_seen_at),
        events=await since_then(NewsEvent.first_seen_at),
        decisions=decisions,
        published=await since_then(NewsPublication.published_at),
        retracted=retracted,
        waiting=await ready_events(session),
        unreleased=unreleased,
        broken_feeds=broken,
        spent=await budget(session, moment),
        radar_usd=radar_usd,
        radar_unknown=dict(radar_unknown.most_common()),
    )


async def send(session: AsyncSession, now: datetime | None = None) -> Daily:
    """Собирает отчёт и отправляет его.

    Отправляется всегда, включая пустые сутки: молчание должно быть
    объяснённым, иначе отсутствие новостей неотличимо от поломки.
    """
    daily = await collect(session, now)
    await deliver(daily.as_text())
    log.info("news_report_sent", published=daily.published, stalled=daily.stalled)
    return daily
