"""Шаг 7 конвейера: доказательная база события.

Сохранённый текст страницы на момент чтения — не то же самое, что текст
кандидата. Кандидат хранит заголовок с лидом, и их хватает, чтобы решить,
интересно ли. Сослаться на них нельзя: цитата, число и дата берутся из
статьи целиком, а статья через неделю может выглядеть иначе — издания правят
опубликованное молча и без пометок.

Поэтому здесь страница читается заново и кладётся в базу вместе с отпечатком
текста. Отпечаток отвечает на вопрос, который иначе задать нечем: изменилось
ли то, на что мы сослались.

Читается только то, что дошло до этого шага, — единицы событий в сутки. Идти
за полным текстом каждой находки значило бы выкачивать интернет ради страниц,
которые отсеются на следующем шаге.
"""

import asyncio
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.features.news.extract import Article, read_async
from app.features.news.fetch import TIMEOUT, USER_AGENT, BlockedError, FetchError, fetch
from app.features.news.filters import url_fingerprint
from app.features.news.models import NewsCandidate, NewsEvent, NewsEvidence
from app.features.news.robots import Robots
from app.features.news.session import release

log = get_logger(__name__)

#: Сколько страниц читаем одновременно. Меньше, чем на обнаружении: здесь
#: важна полнота одного события, а не скорость обхода.
CONCURRENCY: Final = 4

#: Сколько участников события читаем. Больше шести не нужно: доказательная
#: база из шести изданий полнее, чем из двадцати, — двадцатое повторяет первое.
MAX_MEMBERS: Final = 6


@dataclass(frozen=True, slots=True)
class EvidenceReport:
    """Чем закончился сбор по одному событию."""

    wanted: int
    gathered: int
    reused: int
    failed: int

    @property
    def enough(self) -> bool:
        """Есть ли на что ссылаться.

        Одного текста достаточно для официального анонса и мало для всего
        остального, но это решает оценка, а не сбор: здесь важно лишь, что
        доказательная база не пуста.
        """
        return self.gathered + self.reused > 0


class Research:
    """Сбор доказательной базы вокруг события."""

    def __init__(self, session: AsyncSession, client: httpx.AsyncClient | None = None) -> None:
        self._session = session
        self._client = client

    async def gather(self, event: NewsEvent) -> EvidenceReport:
        """Читает страницы участников события и сохраняет их текст."""
        members = sorted(
            event.members,
            key=lambda member: (member.candidate.source.tier, member.role != "primary"),
        )[:MAX_MEMBERS]
        if not members:
            return EvidenceReport(0, 0, 0, 0)

        known = await self._known(event)
        pending = [
            member.candidate
            for member in members
            if url_fingerprint(member.candidate.url) not in known
        ]
        if not pending:
            return EvidenceReport(len(members), 0, len(known), 0)

        # Дальше чтение чужих страниц с паузами на вежливость. Транзакция,
        # открытая запросом о прочитанном, столько не живёт: роль приложения
        # обрывается через тридцать секунд простоя в транзакции.
        await release(self._session)

        client = self._client
        if client is None:
            async with self._own_client() as own:
                pages = await self._gather(own, pending)
        else:
            pages = await self._gather(client, pending)

        stored = self._store(event, pending, pages)
        # Записанное должно быть видно сразу: следующий вызов спрашивает у
        # базы, что уже прочитано, и незаписанное прочиталось бы второй раз.
        await self._session.flush()
        return EvidenceReport(
            wanted=len(members),
            gathered=stored,
            reused=len(known),
            failed=len(pending) - stored,
        )

    async def _known(self, event: NewsEvent) -> set[str]:
        """Отпечатки того, что уже прочитано: перечитывать незачем."""
        rows = await self._session.scalars(
            select(NewsEvidence.url_hash).where(NewsEvidence.event_id == event.id),
        )
        return set(rows.all())

    @staticmethod
    def _own_client() -> httpx.AsyncClient:
        """Клиент на сбор: перенаправления разбирает `fetch`."""
        return httpx.AsyncClient(
            timeout=TIMEOUT,
            headers={"User-Agent": USER_AGENT},
            follow_redirects=False,
            limits=httpx.Limits(max_connections=CONCURRENCY),
        )

    @staticmethod
    async def _gather(
        client: httpx.AsyncClient,
        candidates: list[NewsCandidate],
    ) -> list[Article | None]:
        """Читает страницы участников, соблюдая правила и темп издателя."""
        robots = Robots(client)
        gate = asyncio.Semaphore(CONCURRENCY)

        async def one(candidate: NewsCandidate) -> Article | None:
            async with gate:
                return await Research._page(client, robots, candidate.url)

        return list(await asyncio.gather(*(one(item) for item in candidates)))

    @staticmethod
    async def _page(client: httpx.AsyncClient, robots: Robots, url: str) -> Article | None:
        """Одна страница целиком или None, если читать нельзя или не вышло."""
        try:
            if not await robots.allowed(url):
                return None
            await robots.wait(url)
            got = await fetch(url, client=client)
        except (BlockedError, FetchError, httpx.HTTPError) as exc:
            log.info("news_evidence_unreachable", url=url, error=str(exc)[:120])
            return None

        if got.status >= httpx.codes.BAD_REQUEST:
            return None
        article = await read_async(got.text())
        return None if article.empty else article

    def _store(
        self,
        event: NewsEvent,
        candidates: list[NewsCandidate],
        pages: list[Article | None],
    ) -> int:
        """Кладёт прочитанное в доказательную базу события."""
        now = datetime.now(UTC)
        stored = 0
        for candidate, article in zip(candidates, pages, strict=True):
            if article is None:
                continue
            self._session.add(
                NewsEvidence(
                    event_id=event.id,
                    source_id=candidate.source_id,
                    candidate_id=candidate.id,
                    url=candidate.url,
                    url_hash=url_fingerprint(candidate.url),
                    title=(article.title or candidate.title)[:500],
                    text=article.body,
                    content_hash=hashlib.sha256(article.body.encode()).hexdigest(),
                    tier=candidate.source.tier,
                    published_at=article.published_at or candidate.published_at,
                    fetched_at=now,
                ),
            )
            stored += 1
        return stored
