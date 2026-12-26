"""Записи журнала Гонца: что отправлено, что застряло и почему."""

from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import cache, telegram
from app.core.logging import get_logger
from app.features.seo.indexnow.models import IndexNowBatch, IndexNowUrl
from app.features.seo.indexnow.plan import Change

log = get_logger(__name__)

# Журнал отправок хранится полгода: этого хватает, чтобы ответить «сказали
# ли мы поисковикам об этой правке» за весь квартальный обзор (§22 стратегии).
RETENTION: Final = timedelta(days=180)
# Проблема старше часа — уже не «кэш ещё не сброшен», а поломка.
ALERT_AFTER: Final = timedelta(hours=1)
# Тревога об одном и том же повторяется не чаще раза в сутки.
ALERT_EVERY_SECONDS: Final = 60 * 60 * 24
_ALERT_PREFIX: Final = "indexnow:alert:"
_DETAIL_LIMIT: Final = 500
_LISTED: Final = 10


async def load(session: AsyncSession) -> dict[str, IndexNowUrl]:
    """Все строки журнала по адресу. Блог — сотни адресов, не миллионы."""
    rows = await session.scalars(select(IndexNowUrl))
    return {row.url: row for row in rows}


async def initialized(session: AsyncSession) -> bool:
    """Заведён ли журнал: было ли хоть что-то отправлено или записано как исходное."""
    stmt = select(exists().where(IndexNowUrl.notified_kind.is_not(None)))
    return bool(await session.scalar(stmt))


def _row(session: AsyncSession, rows: dict[str, IndexNowUrl], url: str) -> IndexNowUrl:
    """Строка адреса; новая заводится в сессии."""
    row = rows.get(url)
    if row is None:
        row = IndexNowUrl(url=url, attempts=0)
        session.add(row)
        rows[url] = row
    return row


def mark_sent(
    session: AsyncSession,
    rows: dict[str, IndexNowUrl],
    changes: Iterable[Change],
    now: datetime,
) -> None:
    """Принятые поисковиком изменения становятся тем, что об адресе известно."""
    for change in changes:
        row = _row(session, rows, change.url)
        row.notified_kind = change.kind
        row.notified_lastmod = change.lastmod
        row.notified_at = now
        settle(row)


def mark_seeded(
    session: AsyncSession,
    rows: dict[str, IndexNowUrl],
    changes: Iterable[Change],
) -> None:
    """Исходное состояние: адреса записаны как известные, но не отправленные."""
    for change in changes:
        row = _row(session, rows, change.url)
        row.notified_kind = change.kind
        row.notified_lastmod = change.lastmod
        settle(row)


def mark_problem(
    session: AsyncSession,
    rows: dict[str, IndexNowUrl],
    change: Change,
    detail: str,
    now: datetime,
) -> None:
    """Изменение не отправлено: причина и время её появления сохраняются."""
    row = _row(session, rows, change.url)
    row.pending_kind = change.kind
    row.pending_lastmod = change.lastmod
    row.problem = detail[:_DETAIL_LIMIT]
    row.problem_since = row.problem_since or now
    row.attempts += 1


def settle(row: IndexNowUrl) -> None:
    """Снимает ожидание и проблему: об адресе больше нечего сообщать."""
    row.pending_kind = None
    row.pending_lastmod = None
    row.problem = None
    row.problem_since = None
    row.attempts = 0


async def record(
    session: AsyncSession,
    *,
    reason: str,
    outcome: str,
    urls: list[str],
    status: int | None = None,
    attempts: int = 0,
    error: str | None = None,
) -> None:
    """Добавляет запись в журнал отправок."""
    session.add(
        IndexNowBatch(
            reason=reason,
            outcome=outcome,
            url_count=len(urls),
            urls=urls,
            status_code=status,
            attempts=attempts,
            error=error[:_DETAIL_LIMIT] if error else None,
        ),
    )


async def purge(session: AsyncSession, now: datetime) -> None:
    """Убирает записи журнала отправок старше срока хранения."""
    await session.execute(delete(IndexNowBatch).where(IndexNowBatch.created_at < now - RETENTION))


async def problems(session: AsyncSession) -> list[IndexNowUrl]:
    """Адреса, которые ждут разрешения проблемы, — самые старые первыми."""
    stmt = (
        select(IndexNowUrl)
        .where(IndexNowUrl.problem.is_not(None))
        .order_by(IndexNowUrl.problem_since, IndexNowUrl.url)
    )
    return list(await session.scalars(stmt))


async def alert(topic: str, text: str) -> None:
    """Тревога владельцу — не чаще раза в сутки по одной теме.

    Недоступный Redis не глушит тревогу: лишнее сообщение дешевле
    пропущенного.
    """
    try:
        first = await cache.client().set(
            f"{_ALERT_PREFIX}{topic}", "1", ex=ALERT_EVERY_SECONDS, nx=True
        )
    except Exception as exc:  # noqa: BLE001 — кэш не должен глушить тревогу
        log.warning("indexnow_alert_throttle_unavailable", error=type(exc).__name__)
        first = True
    if first:
        await telegram.deliver(text)


async def warn_stuck(session: AsyncSession, now: datetime) -> int:
    """Поднимает предупреждение об адресах, застрявших дольше часа.

    Адрес из очереди сам не уходит: застрявший висит в журнале, в логе каждого
    прогона и в сообщении владельцу, пока причину не устранят или человек не
    снимет его командой `forget` с объяснением.
    """
    stuck = await problems(session)
    old = [row for row in stuck if row.problem_since and now - row.problem_since > ALERT_AFTER]
    if not stuck:
        return 0
    log.warning("indexnow_stuck", total=len(stuck), older_than_hour=len(old))
    if old:
        lines = "\n".join(f"• {row.url} — {row.problem}" for row in old[:_LISTED])
        more = f"\n…и ещё {len(old) - _LISTED}" if len(old) > _LISTED else ""
        await alert(
            "stuck",
            f"IndexNow: {len(old)} адрес(ов) не отправлены дольше часа.\n{lines}{more}\n"
            "Подробности: deploy/scripts/indexnow.sh status",
        )
    return len(stuck)
