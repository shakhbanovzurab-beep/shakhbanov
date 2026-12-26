"""Сверка: карта сайта против журнала, проверка ответа сайта, отправка, запись.

Один прогон — одна и та же последовательность, кто бы его ни запустил:
задача после публикации, расписание или человек с хоста.

1. Ограничения T-50 (`guard.refusal`). Нельзя — ничего не читается и не шлётся.
2. План: разница карты и журнала (`plan.build`).
3. Предохранитель массовой отправки. Незаведённый журнал или изменений больше
   `INDEXNOW_MAX_BATCH` — автоматический прогон ничего не шлёт и поднимает
   тревогу; такую пачку отправляет только человек с `--bulk`.
4. Сверка с ответом сайта: живое — 200, индексируемо, canonical на себя;
   ушедшее — тот ответ, которым база объяснила уход.
5. Отправка сошедшегося, запись принятого и застрявшего в журнал.
"""

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Final

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.core.metrics import observe_indexnow
from app.features.seo.indexnow import guard, journal
from app.features.seo.indexnow.client import MAX_URLS_PER_REQUEST, Delivery, Sleep, submit
from app.features.seo.indexnow.evidence import Expectation, expectation
from app.features.seo.indexnow.models import IndexNowUrl, UrlKind
from app.features.seo.indexnow.plan import Change, Plan, build
from app.features.seo.indexnow.verify import Check, verify_absent, verify_live
from app.features.seo.redirects import all_rules
from app.features.seo.service import SeoService

log = get_logger(__name__)

# Сколько адресов сайта проверяется одновременно: свой сервер, но тот же,
# что отвечает читателям.
VERIFY_CONCURRENCY: Final = 4


@dataclass(frozen=True, slots=True)
class Options:
    """Как запущен прогон."""

    # Ручной запуск человеком: снимает порог массовой отправки и требование
    # заведённого журнала. Автоматика этот флаг не ставит никогда.
    bulk: bool = False
    # Добавить старые адреса из карты переезда (T-52). Только вместе с bulk.
    legacy: bool = False
    reason: str = "sync"


@dataclass(slots=True)
class Report:
    """Разбор прогона."""

    refused: str | None = None
    planned: int = 0
    sent: int = 0
    held: int = 0
    settled: int = 0
    seeded: int = 0
    stuck: int = 0
    status: int | None = None
    changes: list[Change] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        """Числа прогона для журнала задачи и вывода команды."""
        return {
            "refused": self.refused,
            "planned": self.planned,
            "sent": self.sent,
            "held": self.held,
            "settled": self.settled,
            "seeded": self.seeded,
            "stuck": self.stuck,
            "status": self.status,
        }


class IndexNowSync:
    """Сверяет карту сайта с журналом и сообщает поисковикам о разнице."""

    def __init__(
        self,
        session: AsyncSession,
        site: httpx.AsyncClient,
        api: httpx.AsyncClient,
        *,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._session = session
        self._site = site
        self._api = api
        self._sleep = sleep
        self._now = datetime.now(UTC)

    async def plan(self, *, legacy: bool = False) -> tuple[Plan, dict[str, IndexNowUrl]]:
        """Что изменилось с последней отправки. Ничего не пишет и не шлёт."""
        current = {
            url: lastmod
            for url, lastmod in (await SeoService(self._session).indexable_urls()).items()
            if guard.owns(url)
        }
        rows = await journal.load(self._session)
        planned = build(current, rows)
        if not legacy:
            return planned, rows
        known = {change.url for change in planned.changes} | current.keys()
        old = {f"{guard.origin()}{rule.old_path}" for rule in await all_rules(self._session)}
        extra = [
            Change(url, UrlKind.GONE, None, "старый адрес из карты переезда")
            for url in sorted(old)
            if guard.owns(url) and url not in known and _unannounced(rows.get(url))
        ]
        changes = sorted([*planned.changes, *extra], key=lambda item: item.url)
        return Plan(changes=changes, settled=planned.settled), rows

    async def run(self, options: Options | None = None) -> Report:
        """Один прогон сверки."""
        opts = options or Options()
        refusal = guard.refusal()
        key = guard.indexnow_key()
        if refusal is not None or key is None:
            log.info("indexnow_refused", reason=refusal)
            return Report(refused=refusal)
        if opts.legacy and not opts.bulk:
            return Report(refused="старые адреса отправляются только вместе с --bulk")

        planned, rows = await self.plan(legacy=opts.legacy)
        report = Report(planned=len(planned.changes), changes=planned.changes)
        blocked = await self._blocked(planned.changes, opts)
        if blocked is not None:
            report.refused = blocked
            observe_indexnow("refused", len(planned.changes))
            log.warning("indexnow_bulk_refused", planned=len(planned.changes), reason=blocked)
            await journal.alert(
                "bulk",
                f"IndexNow: сверка нашла {len(planned.changes)} изменений и ничего не "
                f"отправила — {blocked}. План: deploy/scripts/indexnow.sh plan",
            )
            return report

        for url in planned.settled:
            journal.settle(rows[url])
        report.settled = len(planned.settled)
        ready = await self._verify(planned.changes, rows)
        report.held = len(planned.changes) - len(ready)
        if ready:
            await self._send(key, ready, rows, opts.reason, report)
        observe_indexnow("sent", report.sent)
        observe_indexnow("held", report.held)
        await journal.purge(self._session, self._now)
        await self._session.commit()
        report.stuck = await journal.warn_stuck(self._session, self._now)
        return report

    async def seed(self) -> Report:
        """Заводит журнал текущим состоянием карты, ничего не отправляя.

        Только на пустом журнале: на заведённом это записало бы ещё не
        отправленные правки как отправленные, и поисковики о них не узнали бы.
        """
        refusal = guard.refusal()
        if refusal is not None:
            return Report(refused=refusal)
        if await journal.initialized(self._session):
            return Report(refused="журнал уже заведён — seed записал бы правки как отправленные")
        planned, rows = await self.plan()
        live = [change for change in planned.changes if change.kind == UrlKind.LIVE]
        journal.mark_seeded(self._session, rows, live)
        await journal.record(
            self._session, reason="seed", outcome="seeded", urls=[c.url for c in live]
        )
        await self._session.commit()
        log.info("indexnow_seeded", urls=len(live))
        return Report(planned=len(live), seeded=len(live))

    async def forget(self, url: str, reason: str) -> bool:
        """Принимает ожидающее состояние адреса как известное, не отправляя его.

        Единственный способ снять адрес с очереди, кроме устранения причины.
        Требует объяснения: оно ложится в журнал рядом с прежней проблемой.
        """
        row = (await journal.load(self._session)).get(url)
        if row is None or row.pending_kind is None:
            return False
        problem = row.problem
        row.notified_kind = row.pending_kind
        row.notified_lastmod = row.pending_lastmod
        journal.settle(row)
        await journal.record(
            self._session,
            reason="forget",
            outcome="forgotten",
            urls=[url],
            error=f"{reason}; было: {problem}",
        )
        await self._session.commit()
        log.warning("indexnow_forgotten", url=url, reason=reason, problem=problem)
        return True

    async def _blocked(self, changes: list[Change], opts: Options) -> str | None:
        """Почему автоматический прогон не вправе отправить этот план."""
        if opts.bulk or not changes:
            return None
        if not await journal.initialized(self._session):
            return (
                "журнал не заведён: первый прогон только вручную "
                "(indexnow.sh seed или sync --bulk)"
            )
        if len(changes) > settings.indexnow_max_batch:
            return (
                f"{len(changes)} адресов больше порога {settings.indexnow_max_batch}: "
                "массовая отправка только вручную (indexnow.sh sync --bulk)"
            )
        return None

    async def _verify(self, changes: list[Change], rows: dict[str, IndexNowUrl]) -> list[Change]:
        """Сверяет изменения с ответом сайта; несошедшееся остаётся в очереди."""
        # Ожидания читаются из базы по очереди: сессия не терпит параллельных
        # запросов. Параллельны только обращения к сайту.
        expected: dict[str, Expectation] = {}
        for change in changes:
            if change.kind == UrlKind.GONE:
                expected[change.url] = await expectation(self._session, change.url)
        gate = asyncio.Semaphore(VERIFY_CONCURRENCY)

        async def check(change: Change) -> Check:
            async with gate:
                if change.kind == UrlKind.LIVE:
                    return await verify_live(self._site, change.url)
                return await verify_absent(self._site, change.url, expected[change.url])

        checks = await asyncio.gather(*(check(change) for change in changes))
        ready: list[Change] = []
        for change, result in zip(changes, checks, strict=True):
            if result.ok:
                ready.append(change)
                continue
            detail = result.detail or "ответ сайта не сошёлся"
            journal.mark_problem(self._session, rows, change, detail, self._now)
            log.warning("indexnow_verify_mismatch", url=change.url, kind=change.kind, detail=detail)
        return ready

    async def _send(
        self,
        key: str,
        ready: list[Change],
        rows: dict[str, IndexNowUrl],
        reason: str,
        report: Report,
    ) -> None:
        """Отправляет сошедшееся пачками и записывает исход каждой."""
        for start in range(0, len(ready), MAX_URLS_PER_REQUEST):
            part = ready[start : start + MAX_URLS_PER_REQUEST]
            urls = [change.url for change in part]
            delivery = await submit(self._api, key, urls, sleep=self._sleep)
            outcome = _outcome(delivery)
            await journal.record(
                self._session,
                reason=reason,
                outcome=outcome,
                urls=urls,
                status=delivery.status,
                attempts=delivery.attempts,
                error=delivery.error,
            )
            report.status = delivery.status
            if delivery.accepted:
                journal.mark_sent(self._session, rows, part, self._now)
                report.sent += len(part)
                continue
            for change in part:
                journal.mark_problem(
                    self._session, rows, change, f"поисковик не принял: {delivery.error}", self._now
                )
            report.held += len(part)
            if delivery.rejected:
                await journal.alert(
                    "rejected",
                    f"IndexNow отверг пачку из {len(urls)} адресов: {delivery.error}. "
                    "Проверьте ключ и файл /<ключ>.txt на боевом хосте.",
                )


def _outcome(delivery: Delivery) -> str:
    """Исход пачки для журнала."""
    if delivery.accepted:
        return "accepted"
    return "rejected" if delivery.rejected else "failed"


def _unannounced(row: IndexNowUrl | None) -> bool:
    """Старый адрес ещё не сообщён поисковикам как ушедший."""
    return row is None or row.notified_kind is None
