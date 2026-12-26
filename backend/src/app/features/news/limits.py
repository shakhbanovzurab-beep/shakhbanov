"""Предохранители: сколько машине можно за сутки.

Автономная система без потолка — это не автономная система, а авария,
отложенная до первой ошибки в отборе. Здесь три предела, и каждый отвечает за
свой способ всё испортить.

**Потолок публикаций.** Машина, решившая, что сегодня важный день, способна
выпустить два десятка заметок. Читателю это хуже, чем молчание: лента, в
которой всё важно, не содержит важного. Предел стоит на сутках и считается по
факту выпуска, а не по намерению.

**Потолок расхода.** Дорогая модель зовётся считанные разы, но ошибка в
отборе превращает «считанные» в «сколько получится». При превышении машина
переходит на режим, где пишет только о первоисточниках; при двукратном —
останавливается совсем и зовёт человека.

**Тишина как отказ.** Прогон, не нашедший ни одной ленты живой, — это не
спокойный день, а сломанная сеть, и молчать о нём нельзя.

Пределы живут в настройках, потому что первый месяц их придётся двигать. Но
двигать их нужно осознанно: снятый предохранитель обнаруживается не тогда,
когда его сняли, а тогда, когда он был бы нужен.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.core.telegram import deliver
from app.features.news.draft_models import NewsDraft, NewsPublication
from app.features.news.models import NewsEvent, NewsRun
from app.shared.enums import NewsEventState

log = get_logger(__name__)

#: Окно, на котором считаются пределы.
WINDOW: Final = timedelta(hours=24)


@dataclass(frozen=True, slots=True)
class Budget:
    """Сколько потрачено и сколько выпущено за сутки."""

    spent_usd: float
    published: int

    @property
    def over_budget(self) -> bool:
        """Расход превысил дневной предел."""
        return self.spent_usd >= settings.news_daily_budget_usd

    @property
    def way_over(self) -> bool:
        """Расход превысил предел вдвое: это уже не перерасход, а поломка."""
        return self.spent_usd >= 2 * settings.news_daily_budget_usd

    @property
    def quota_spent(self) -> bool:
        """Дневная норма публикаций выбрана."""
        return self.published >= settings.news_daily_posts

    def as_dict(self) -> dict[str, object]:
        """Для журнала и отчёта."""
        return {
            "spent_usd": round(self.spent_usd, 4),
            "published": self.published,
            "budget_usd": settings.news_daily_budget_usd,
            "posts_limit": settings.news_daily_posts,
        }


async def budget(session: AsyncSession, now: datetime | None = None) -> Budget:
    """Считает расход и выпуск за последние сутки.

    По факту, а не по намерению: потраченное записано в черновиках,
    выпущенное — в публикациях, и оба числа переживают перезапуск воркера.
    """
    since = (now or datetime.now(UTC)) - WINDOW
    spent = await session.scalar(
        select(func.coalesce(func.sum(NewsDraft.cost_usd), 0.0)).where(
            NewsDraft.created_at >= since,
        ),
    )
    spent = float(spent or 0.0) + await runs_spent(session, since=since)
    published = await session.scalar(
        select(func.count())
        .select_from(NewsPublication)
        .where(NewsPublication.published_at >= since),
    )
    return Budget(spent_usd=spent, published=int(published or 0))


async def runs_spent(session: AsyncSession, *, since: datetime, stage: str | None = None) -> float:
    """Расход прогонов, записанный в их разбор: триаж, векторы, радар.

    Письмо считается по черновикам, всё остальное — здесь. Первая редакция
    предела видела только письмо, и триаж с векторами шли мимо счёта: центы,
    но предохранитель, который видит не всё, обещает больше, чем держит.
    """
    stmt = select(func.coalesce(func.sum(NewsRun.stats["spent_usd"].as_float()), 0.0)).where(
        NewsRun.created_at >= since,
    )
    if stage is not None:
        stmt = stmt.where(NewsRun.stage == stage)
    return float(await session.scalar(stmt) or 0.0)


@dataclass(frozen=True, slots=True)
class Allowance:
    """Что машине разрешено прямо сейчас."""

    may_write: bool
    may_publish: bool
    official_only: bool
    reason: str | None

    @property
    def halted(self) -> bool:
        """Машина остановлена совсем."""
        return not self.may_write and not self.may_publish


def allowance(spent: Budget) -> Allowance:
    """Решает, что машине сейчас можно.

    Порядок от худшего к лучшему: двукратный перерасход останавливает всё,
    обычный оставляет только первоисточники, выбранная норма публикаций
    оставляет письмо — написанное подождёт завтрашнего дня и не пропадёт.
    """
    if spent.way_over:
        return Allowance(
            may_write=False,
            may_publish=False,
            official_only=True,
            reason="расход вдвое выше дневного предела",
        )
    if spent.over_budget:
        return Allowance(
            may_write=True,
            may_publish=True,
            official_only=True,
            reason="расход выше дневного предела: только первоисточники",
        )
    if spent.quota_spent:
        return Allowance(
            may_write=True,
            may_publish=False,
            official_only=False,
            reason="дневная норма публикаций выбрана",
        )
    return Allowance(may_write=True, may_publish=True, official_only=False, reason=None)


async def announce(spent: Budget, permit: Allowance) -> None:
    """Сообщает человеку, когда предохранитель сработал.

    Молчащий предохранитель хуже отсутствующего: система выглядит работающей,
    а на деле стоит, и узнают об этом по отсутствию новостей через сутки.
    """
    if permit.reason is None:
        return
    log.warning("news_limit_hit", reason=permit.reason, **spent.as_dict())
    if permit.halted:
        await deliver(
            f"Новостная машина остановлена: {permit.reason}. "
            f"Потрачено ${spent.spent_usd:.2f} за сутки при пределе "
            f"${settings.news_daily_budget_usd:.2f}.",
        )


def spend(draft: NewsDraft, usage: float) -> None:
    """Записывает расход на черновик.

    Стоимость берётся из ответа провайдера, а не из прикидки по токенам:
    цены меняются, а счёт приходит по факту.
    """
    draft.cost_usd = round(draft.cost_usd + usage, 6)


async def ready_events(session: AsyncSession) -> int:
    """Сколько событий решено писать и ещё не написано.

    Нужно для отчёта: очередь, которая растёт день за днём, означает, что
    машина отбирает больше, чем успевает писать, — и это видно раньше, чем
    по расходу.
    """
    return int(
        await session.scalar(
            select(func.count())
            .select_from(NewsEvent)
            .where(NewsEvent.state == NewsEventState.READY),
        )
        or 0,
    )
