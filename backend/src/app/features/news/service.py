"""Прогон обнаружения: опросить ленты, сложить найденное, записать итог.

Сеть и база разведены нарочно. Опрос идёт параллельно — двести лент подряд
это двести ожиданий по несколько секунд, то есть полчаса на прогон, — а запись
последовательно, одной сессией: `AsyncSession` не рассчитан на одновременное
использование из нескольких задач, и попытка сэкономить здесь даёт не скорость,
а порчу состояния соединения.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.telegram import deliver
from app.features.news.discovery import Poll, poll
from app.features.news.fetch import TIMEOUT, USER_AGENT
from app.features.news.models import NewsRun
from app.features.news.repository import NewsRepository
from app.features.news.source_models import NewsFeed

log = get_logger(__name__)

#: Сколько лент опрашиваем одновременно. Упираемся не в свои ресурсы, а в
#: приличия: сотня одновременных соединений к чужим сайтам выглядит как
#: нагрузочное тестирование, а не как чтение ленты.
CONCURRENCY: Final = 12

#: Потолок на прогон. Лент меньше, но задача не должна уметь заниматься
#: бесконечностью, если реестр вырастет.
MAX_FEEDS: Final = 300


@dataclass(frozen=True, slots=True)
class DiscoveryReport:
    """Чем закончился прогон обнаружения."""

    feeds: int
    polled: int
    unchanged: int
    failed: int
    items: int
    fresh: int

    def as_dict(self) -> dict[str, object]:
        """Для записи в прогон и для журнала."""
        return {
            "feeds": self.feeds,
            "polled": self.polled,
            "unchanged": self.unchanged,
            "failed": self.failed,
            "items": self.items,
            "fresh": self.fresh,
        }


class Discovery:
    """Опрос лент реестра."""

    def __init__(self, session: AsyncSession, client: httpx.AsyncClient | None = None) -> None:
        self._session = session
        self._repo = NewsRepository(session)
        self._client = client

    async def run(self, limit: int = MAX_FEEDS) -> DiscoveryReport:
        """Опрашивает все ленты, которым пора, и складывает найденное."""
        started = datetime.now(UTC)
        feeds = await self._repo.due_feeds(limit=limit)
        if not feeds:
            return DiscoveryReport(0, 0, 0, 0, 0, 0)

        client = self._client
        if client is None:
            async with self._own_client() as own:
                results = await self._gather(own, feeds)
        else:
            results = await self._gather(client, feeds)

        report = await self._store(feeds, results)
        await self._record(started, report)
        log.info("news_discovery_done", **report.as_dict())
        return report

    @staticmethod
    def _own_client() -> httpx.AsyncClient:
        """Клиент на прогон: соединения переиспользуются между лентами."""
        return httpx.AsyncClient(
            timeout=TIMEOUT,
            headers={"User-Agent": USER_AGENT},
            # Перенаправления разбирает `fetch` сам: каждый переход обязан
            # пройти проверку адреса заново.
            follow_redirects=False,
            limits=httpx.Limits(max_connections=CONCURRENCY),
        )

    @staticmethod
    async def _gather(client: httpx.AsyncClient, feeds: list[NewsFeed]) -> list[Poll]:
        """Опрашивает ленты параллельно, сохраняя порядок."""
        gate = asyncio.Semaphore(CONCURRENCY)

        async def one(feed: NewsFeed) -> Poll:
            async with gate:
                return await poll(
                    feed.url,
                    client=client,
                    kind=feed.kind,
                    prefix=feed.path_prefix or None,
                    etag=feed.etag,
                    modified=feed.modified_at,
                )

        return list(await asyncio.gather(*(one(feed) for feed in feeds)))

    async def _store(self, feeds: list[NewsFeed], results: list[Poll]) -> DiscoveryReport:
        """Записывает исходы опроса и найденное — одной сессией, по очереди."""
        unchanged = failed = items = fresh = 0
        for feed, result in zip(feeds, results, strict=True):
            was_enabled = feed.enabled
            await self._repo.save_poll(feed, result)
            if not result.ok:
                failed += 1
                log.warning("news_feed_failed", url=feed.url, error=result.error)
                if was_enabled and not feed.enabled:
                    # Отключение молчало: 15 сентября так выпали Google и
                    # DeepMind, и месяц этого не замечал никто.
                    await deliver(
                        f"Новостная машина отключила ленту {feed.source.name} ({feed.url}) "
                        f"после {feed.failure_streak} провалов подряд: {result.error}. "
                        "Вернуть — миграцией реестра.",
                    )
                continue
            if result.unchanged:
                unchanged += 1
                continue
            items += len(result.items)
            fresh += await self._repo.store(feed, result.items)

        await self._session.commit()
        return DiscoveryReport(
            feeds=len(feeds),
            polled=len(feeds) - failed,
            unchanged=unchanged,
            failed=failed,
            items=items,
            fresh=fresh,
        )

    async def _record(self, started: datetime, report: DiscoveryReport) -> None:
        """Оставляет след прогона.

        Нужен не для отладки: по этой таблице видно, что машина работает, и
        видно это без доступа к журналам процесса.
        """
        self._session.add(
            NewsRun(
                stage="discovery",
                started_at=started,
                finished_at=datetime.now(UTC),
                ok=report.failed < report.feeds,
                stats=report.as_dict(),
            ),
        )
        await self._session.commit()
