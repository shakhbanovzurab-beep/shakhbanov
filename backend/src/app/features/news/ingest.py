"""Чтение страниц кандидатов.

Шаг существует по двум причинам, и обе видны на живом потоке.

Первая: у части находок нет заголовка. Издатели без ленты читаются по карте
сайта, а в карте есть только адрес и дата правки — заголовок приходится
брать из адреса, и «claude corps» вместо «Introducing Claude Corps» не годится
ни для сравнения, ни для показа.

Вторая: дате из карты сайта верить нельзя. Это время последней правки
страницы, а не публикации. У Anthropic анонс 2023 года приезжает с датой
позавчерашнего дня, и без чтения страницы он вышел бы новостью дня.

Читаются не все подряд: только те, у кого нет лида. У ленты он есть, и
тревожить чужой сервер ради того, что уже прислано, незачем.
"""

import asyncio
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final
from urllib.parse import urlsplit

import httpx
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import get_logger
from app.features.news.extract import Article, read_async
from app.features.news.fetch import TIMEOUT, USER_AGENT, BlockedError, FetchError, fetch
from app.features.news.models import NewsCandidate, NewsRun
from app.features.news.robots import Robots
from app.features.news.session import release
from app.shared.enums import NewsCandidateState

log = get_logger(__name__)

#: Сколько страниц читаем одновременно. Меньше, чем лент: там мы берём один
#: файл у издателя, здесь — несколько страниц подряд, и торопиться незачем.
CONCURRENCY: Final = 6

#: Потолок на прогон. Чтение — самая долгая часть этапа наблюдения, и она не
#: должна уметь занять собой всё время.
MAX_PAGES: Final = 300

#: Длина заголовка: колонка шире, обрезка про заведомо кривые страницы.
TITLE_LIMIT: Final = 480

#: Сколько страниц одного сайта берём за прогон.
#:
#: Пауза между обращениями от отказов не спасает — проверено: Anthropic
#: отдаёт страницы подряд с паузой в две секунды и отказывает на сто
#: двадцатой, а Hugging Face отвечает 429. Защита издателя считает объём, а не
#: частоту, и спорить с ней бессмысленно.
#:
#: Ограничение к тому же честнее по смыслу. Сто двадцать страниц одного
#: издателя набираются один раз — в первый заход, когда карта сайта отдаёт всё
#: за неделю; дальше их единицы. Разложить этот разовый всплеск на несколько
#: часов ничего не стоит, а выглядеть при этом мы будем читателем, а не
#: выгрузкой.
MAX_PER_HOST: Final = 20


@dataclass(frozen=True, slots=True)
class IngestReport:
    """Итог прогона чтения."""

    seen: int
    read: int
    blocked: int
    empty: int
    failed: int
    postponed: int
    redated: int

    def as_dict(self) -> dict[str, object]:
        """Для записи в прогон и для журнала."""
        return {
            "seen": self.seen,
            "read": self.read,
            "blocked": self.blocked,
            "empty": self.empty,
            "failed": self.failed,
            "postponed": self.postponed,
            "redated": self.redated,
        }


#: Ответы, означающие «реже», а не «нельзя». Страница за ними никуда не
#: делась, и следующий прогон её прочтёт.
_TOO_FAST: Final = (httpx.codes.FORBIDDEN, httpx.codes.TOO_MANY_REQUESTS)

#: Причины, по которым кандидат откладывается, а не признаётся негодным.
POSTPONED: Final = ("rate", "cooldown")

#: Причины, за которыми стоит запрет издателя, а не поломка.
REFUSED: Final = ("robots", "blocked")


@dataclass(frozen=True, slots=True)
class _Page:
    """Что вышло из чтения одной страницы."""

    article: Article | None
    reason: str | None


class Ingestor:
    """Чтение страниц у кандидатов, которым не хватает текста."""

    def __init__(self, session: AsyncSession, client: httpx.AsyncClient | None = None) -> None:
        self._session = session
        self._client = client

    async def run(self, limit: int = MAX_PAGES) -> IngestReport:
        """Читает страницы и дополняет кандидатов прочитанным."""
        started = datetime.now(UTC)
        candidates = await self._pending(limit)
        if not candidates:
            return IngestReport(0, 0, 0, 0, 0, 0, 0)

        # Дальше минуты чужой сети с паузами на вежливость, и транзакция их
        # не переживёт: роль приложения обрывается через тридцать секунд
        # простоя в транзакции.
        await release(self._session)

        client = self._client
        if client is None:
            async with self._own_client() as own:
                pages = await self._gather(own, candidates)
        else:
            pages = await self._gather(client, candidates)

        report = self._apply(candidates, pages)
        await self._session.commit()
        await self._record(started, report)
        log.info("news_ingest_done", **report.as_dict())
        return report

    async def _pending(self, limit: int) -> list[NewsCandidate]:
        """Кандидаты без лида: остальным чтение ничего не добавит.

        Выбирается с запасом, потому что доля одного издателя в очереди
        ограничена: без запаса прогон, упершийся в квоту Anthropic, не прочёл
        бы никого другого.
        """
        stmt: Select[tuple[NewsCandidate]] = (
            select(NewsCandidate)
            .options(selectinload(NewsCandidate.source))
            .where(
                NewsCandidate.state == NewsCandidateState.NEW,
                NewsCandidate.summary.is_(None),
            )
            .order_by(NewsCandidate.first_seen_at.desc())
            .limit(limit * 4)
        )
        rows = (await self._session.scalars(stmt)).all()

        taken: Counter[str] = Counter()
        queue: list[NewsCandidate] = []
        for candidate in rows:
            host = urlsplit(candidate.url).netloc
            if taken[host] >= MAX_PER_HOST:
                continue
            taken[host] += 1
            queue.append(candidate)
            if len(queue) >= limit:
                break
        return queue

    @staticmethod
    def _own_client() -> httpx.AsyncClient:
        """Клиент на прогон: соединения переиспользуются между страницами."""
        return httpx.AsyncClient(
            timeout=TIMEOUT,
            headers={"User-Agent": USER_AGENT},
            # Перенаправления разбирает `fetch`: каждый переход обязан пройти
            # проверку адреса заново.
            follow_redirects=False,
            limits=httpx.Limits(max_connections=CONCURRENCY),
        )

    async def _gather(
        self,
        client: httpx.AsyncClient,
        candidates: list[NewsCandidate],
    ) -> list[_Page]:
        """Читает страницы параллельно, сохраняя порядок."""
        robots = Robots(client)
        gate = asyncio.Semaphore(CONCURRENCY)

        async def one(candidate: NewsCandidate) -> _Page:
            async with gate:
                return await self._page(client, robots, candidate.url)

        return list(await asyncio.gather(*(one(item) for item in candidates)))

    @staticmethod
    async def _permitted(robots: Robots, url: str) -> str | None:
        """Причина не ходить на страницу, если такая есть."""
        if not await robots.allowed(url):
            return "robots"
        # Хост уже просил нас сбавить. Настаивать значит нарываться на запрет,
        # а страница никуда не денется.
        return "cooldown" if robots.cooling(url) else None

    @classmethod
    async def _page(cls, client: httpx.AsyncClient, robots: Robots, url: str) -> _Page:
        """Одна страница: правила, темп, загрузка, разбор."""
        try:
            refusal = await cls._permitted(robots, url)
            if refusal is not None:
                return _Page(None, refusal)
            await robots.wait(url)
            got = await fetch(url, client=client)
        except BlockedError as exc:
            log.warning("news_page_blocked", url=url, error=str(exc))
            return _Page(None, "blocked")
        except (FetchError, httpx.HTTPError) as exc:
            return _Page(None, str(exc)[:100] or type(exc).__name__)

        if got.status in _TOO_FAST:
            robots.penalise(url)
            log.info("news_page_rate_limited", url=url, status=got.status)
            return _Page(None, "rate")
        if got.status >= httpx.codes.BAD_REQUEST:
            return _Page(None, f"http_{got.status}")
        return _Page(await read_async(got.text()), None)

    def _apply(self, candidates: list[NewsCandidate], pages: list[_Page]) -> IngestReport:
        """Переносит прочитанное в кандидатов."""
        got = blocked = empty = failed = later = redated = 0
        for candidate, page in zip(candidates, pages, strict=True):
            if page.reason in POSTPONED:
                # Состояние не трогаем: кандидат остаётся новым и достанется
                # следующему прогону. Записать сюда отказ значило бы потерять
                # страницу из-за чужого лимита.
                later += 1
                continue
            if page.article is None:
                candidate.state = NewsCandidateState.FAILED
                candidate.reject_reason = page.reason
                blocked += page.reason in REFUSED
                failed += page.reason not in REFUSED
                continue
            if page.article.empty:
                # Страница-приложение без текста в разметке. Не ошибка сети и
                # не отказ издателя — просто отсюда читать нечем.
                candidate.state = NewsCandidateState.FAILED
                candidate.reject_reason = "no_text"
                empty += 1
                continue

            if page.article.title:
                candidate.title = page.article.title[:TITLE_LIMIT]
            candidate.summary = page.article.lead
            if page.article.published_at is not None:
                redated += page.article.published_at.date() != (
                    candidate.published_at.date() if candidate.published_at else None
                )
                candidate.published_at = page.article.published_at
            candidate.state = NewsCandidateState.FETCHED
            got += 1

        return IngestReport(
            seen=len(candidates),
            read=got,
            blocked=blocked,
            empty=empty,
            failed=failed,
            postponed=later,
            redated=redated,
        )

    async def _record(self, started: datetime, report: IngestReport) -> None:
        """Оставляет след прогона."""
        self._session.add(
            NewsRun(
                stage="ingest",
                started_at=started,
                finished_at=datetime.now(UTC),
                ok=report.read > 0 or report.seen == 0,
                stats=report.as_dict(),
            ),
        )
        await self._session.commit()
