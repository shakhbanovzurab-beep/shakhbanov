"""Поисковый радар: события, которых нет в наших лентах.

Ленты видят только тех, кто в реестре, и только то, что попало в голову
ленты. Замер 12 октября: поисковая модель за двое суток назвала двенадцать
событий, и большую часть из них машина не видела вовсе — британского
правительства, Reuters и FT в реестре нет, а из ленты arXiv берутся первые
шестьдесят записей из сотен.

Радар — ещё один канал находок, а не судья. От модели берутся **только
адреса**. Заголовок, лид, дата и текст приходят потом из самой страницы, через
обычное чтение (`ingest.py` и `fetch.py`), а решение принимает тот же
конвейер, что и для ленты. Поэтому ни одно слово модели не попадает в статью и
ни одно её «подтверждено» не засчитывается: замер показал, что она путает
даты публикации и события и выдаёт пересказ пресс-релиза за независимое
подтверждение.

Источник находки определяется по домену из реестра — модель источники не
выбирает. Адрес незнакомого домена в конвейер не идёт, а попадает в отчёт
человеку: это кандидат в реестр, и заводит его миграция, а не машина.

У радара свой дневной предел (`news_radar_daily_usd`) и отдельный счёт в
прогонах: поиск — самый дорогой вызов на единицу пользы, и общий предел
машины не должен уходить на него незаметно.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.features.news.discovery import FeedItem, title_from_url
from app.features.news.filters import canonical_url
from app.features.news.limits import runs_spent
from app.features.news.llm import ModelRefusedError, Structured
from app.features.news.models import NewsRun
from app.features.news.repository import NewsRepository
from app.features.news.source_models import NewsSource

log = get_logger(__name__)

#: Имя этапа в журнале прогонов: по нему считается дневной предел радара.
STAGE: Final = "radar"

#: Окно дневного предела.
WINDOW: Final = timedelta(hours=24)

#: Потолок ответа. Двенадцать событий со ссылками — около трёх тысяч токенов;
#: запас на длинные адреса, но не на сочинение.
MAX_TOKENS: Final = 6000

#: Запас на один прогон при проверке предела. Замер: $0.046–0.054 за прогон;
#: потолок ответа при $15 за миллион — $0.09, плюс плата за поиск. Прогон
#: начинается, только если и с этим запасом предел не будет превышен.
RUN_RESERVE: Final = 0.15

#: Сколько заголовков оставить в журнале прогона — для отчёта человеку.
HEADLINES: Final = 12

PROMPT_FILE: Final = Path(__file__).with_name("radar_prompt.md")


class RadarEvent(BaseModel):
    """Событие, как его назвала поисковая модель."""

    headline: str = Field(max_length=400)
    category: str = Field(max_length=60)
    event_date: str = Field(max_length=20)
    primary_source: str | None = Field(default=None, max_length=1000)
    coverage: list[str] = Field(default_factory=list, max_length=8)
    verification: str = Field(max_length=200)


class RadarAnswer(BaseModel):
    """Ответ радара по схеме."""

    events: list[RadarEvent] = Field(default_factory=list, max_length=12)


@dataclass(frozen=True, slots=True)
class Sorted:
    """Адреса ответа, разложенные по реестру."""

    found: list[tuple[NewsSource, FeedItem]]
    unknown: Counter[str]
    dropped: int


@dataclass(frozen=True, slots=True)
class RadarReport:
    """Чем закончился прогон радара."""

    skipped: str | None = None
    events: int = 0
    known: int = 0
    fresh: int = 0
    dropped: int = 0
    spent_usd: float = 0.0
    unknown: dict[str, int] = field(default_factory=dict)
    headlines: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        """Для записи в прогон и для журнала. `spent_usd` читает предел."""
        return {
            "skipped": self.skipped,
            "events": self.events,
            "known": self.known,
            "fresh": self.fresh,
            "dropped": self.dropped,
            "spent_usd": round(self.spent_usd, 6),
            "unknown": self.unknown,
            "headlines": self.headlines,
        }


@cache
def _prompt() -> str:
    """Правила поиска — редакционный текст, а не код, поэтому лежат файлом."""
    return PROMPT_FILE.read_text(encoding="utf-8")


def host_of(url: str) -> str:
    """Хост без `www.` и порта, в нижнем регистре."""
    host = (urlsplit(url).hostname or "").lower()
    return host.removeprefix("www.")


def source_for(host: str, sources: list[NewsSource]) -> NewsSource | None:
    """Источник реестра для хоста: сам домен или его поддомен.

    Самое длинное совпадение побеждает: у `blog.google` и `google` разные
    записи, и поддомен не должен уходить к родителю.
    """
    matches = [s for s in sources if host == s.domain or host.endswith(f".{s.domain}")]
    return max(matches, key=lambda s: len(s.domain), default=None)


def looks_like_article(url: str) -> bool:
    """Не главная и не раздел.

    Модель, которой велено давать прямые ссылки, всё равно отвечает адресом
    вроде `nvidianews.nvidia.com/news` — проверено живым запросом. Такой адрес
    не статья: прочитанный, он дал бы лид раздела вместо события. Отсекается
    пустой путь и единственный сегмент без цифр и дефисов — `/news`, `/blog`.
    """
    parts = [part for part in urlsplit(url).path.split("/") if part]
    if not parts:
        return False
    if len(parts) > 1:
        return True
    tail = parts[0]
    return "-" in tail or any(char.isdigit() for char in tail)


def sort_urls(answer: RadarAnswer, sources: list[NewsSource]) -> Sorted:
    """Раскладывает адреса ответа: в конвейер, в отчёт или в отказ."""
    found: dict[str, tuple[NewsSource, FeedItem]] = {}
    unknown: Counter[str] = Counter()
    dropped = 0
    for event in answer.events:
        raw = [event.primary_source, *event.coverage]
        for url in (item.strip() for item in raw if item):
            try:
                clean = canonical_url(url)
            except ValueError:
                dropped += 1
                continue
            if urlsplit(clean).scheme not in {"http", "https"} or not looks_like_article(clean):
                dropped += 1
                continue
            host = host_of(clean)
            source = source_for(host, sources)
            if source is None:
                unknown[host] += 1
                continue
            item = FeedItem(url=clean, title=title_from_url(clean), summary=None, published_at=None)
            found.setdefault(clean, (source, item))
    return Sorted(found=list(found.values()), unknown=unknown, dropped=dropped)


async def radar_day(session: AsyncSession, since: datetime) -> tuple[float, Counter[str]]:
    """Расход радара и незнакомые домены за окно — для отчёта человеку."""
    stmt = select(NewsRun.stats).where(NewsRun.stage == STAGE, NewsRun.created_at >= since)
    spent = 0.0
    unknown: Counter[str] = Counter()
    for stats in (await session.scalars(stmt)).all():
        if not stats:
            continue
        cost = stats.get("spent_usd")
        spent += float(cost) if isinstance(cost, int | float) else 0.0
        hosts = stats.get("unknown")
        if isinstance(hosts, dict):
            unknown.update({str(k): int(v) for k, v in hosts.items() if isinstance(v, int)})
    return spent, unknown


class Radar:
    """Прогон поискового радара."""

    def __init__(self, session: AsyncSession, client: httpx.AsyncClient | None = None) -> None:
        self._session = session
        self._repo = NewsRepository(session)
        self._ask = Structured(client)

    async def run(self, now: datetime | None = None) -> RadarReport:
        """Спрашивает модель, если предел позволяет, и кладёт находки."""
        started = now or datetime.now(UTC)
        spent = await runs_spent(self._session, since=started - WINDOW, stage=STAGE)
        if spent + RUN_RESERVE > settings.news_radar_daily_usd:
            report = RadarReport(skipped="daily_limit")
            log.info("news_radar_limit", spent_usd=round(spent, 4))
            await self._record(started, report)
            return report

        try:
            answer = await self._ask.ask(
                schema=RadarAnswer,
                system=_prompt(),
                user=f"Current time: {started:%Y-%m-%d %H:%M} UTC. Return the JSON report.",
                model=settings.news_radar_model,
                max_tokens=MAX_TOKENS,
            )
        except ModelRefusedError as exc:
            report = RadarReport(skipped="refused", spent_usd=self._ask.spent_usd)
            await self._record(started, report, error=str(exc)[:500])
            return report

        sources = await self._repo.sources()
        ranked = sort_urls(answer, sources)
        fresh = await self._repo.store_found(ranked.found)
        report = RadarReport(
            events=len(answer.events),
            known=len(ranked.found),
            fresh=fresh,
            dropped=ranked.dropped,
            spent_usd=self._ask.spent_usd,
            unknown=dict(ranked.unknown.most_common()),
            headlines=[event.headline[:160] for event in answer.events[:HEADLINES]],
        )
        await self._record(started, report)
        log.info("news_radar_done", **report.as_dict())
        return report

    async def _record(
        self,
        started: datetime,
        report: RadarReport,
        error: str | None = None,
    ) -> None:
        """След прогона — он же счёт дневного предела радара."""
        self._session.add(
            NewsRun(
                stage=STAGE,
                started_at=started,
                finished_at=datetime.now(UTC),
                ok=error is None,
                stats=report.as_dict(),
                error=error,
            ),
        )
        await self._session.commit()
