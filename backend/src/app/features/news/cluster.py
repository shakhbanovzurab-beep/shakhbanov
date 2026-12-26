"""Сборка находок в события.

Кандидат — это статья, событие — то, о чём она. Одно событие даёт одну
публикацию, поэтому вопрос «новая это новость или та же самая» решается
здесь, и решается он двумя условиями сразу.

**Почему двумя.** Близость векторов сама по себе не разделяет. Замер на
настоящих заголовках: «OpenAI releases o5 reasoning model» и «Anthropic
releases Claude Opus 5» дают косинус 0.865 — больше, чем настоящая пара об
одном событии («Apple releases iOS 27 with Siri AI» против «Apple releases
test of redesigned Siri AI», 0.852). Тексты действительно похожи: обе фразы
сообщают, что лаборатория выпустила модель. События разные, и различают их
только имена. Поэтому к близости добавлено пересечение по именам, и пройти
надо обе проверки.

**Почему не лексической мерой.** Пробовал: у настоящих пар об одном событии
доля общих слов 0.15–0.30, ровно как у несвязанных пар внутри одной темы.
Порога между ними нет — издания пишут об одном событии своими словами.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.core.vectors import ensure_news_collection
from app.features.leo.embeddings import EmbeddingClient
from app.features.news.cluster_events import SYNDICATION, EventMembership, named
from app.features.news.cluster_triage import WAITING, triage
from app.features.news.filters import common_names
from app.features.news.models import NewsCandidate, NewsRun
from app.features.news.repository import NewsRepository
from app.features.news.session import release
from app.shared.enums import NewsCandidateState

log = get_logger(__name__)

#: Эмбеддинги уходят пачками: один запрос на полсотни кандидатов вместо
#: полусотни запросов.
EMBED_BATCH: Final = 64

#: Сколько знаков кандидата уходит в вектор. Хвост статьи у разных изданий
#: свой и размывает центроид — берётся голова, где сказано главное.
EMBED_CHARS: Final = 600


@dataclass(frozen=True, slots=True)
class ClusterReport:
    """Итог прогона сборки."""

    seen: int
    rejected: int
    embedded: int
    events_created: int
    merged: int
    syndication: int

    def as_dict(self) -> dict[str, object]:
        """Для записи в прогон и для журнала."""
        return {
            "seen": self.seen,
            "rejected": self.rejected,
            "embedded": self.embedded,
            "events_created": self.events_created,
            "merged": self.merged,
            "syndication": self.syndication,
        }


def _text(candidate: NewsCandidate) -> str:
    """Что уходит в вектор: заголовок и начало лида."""
    return f"{candidate.title}. {candidate.summary or ''}"[:EMBED_CHARS].strip()


class Clusterer(EventMembership):
    """Сборка кандидатов в события."""

    def __init__(self, session: AsyncSession, embedder: EmbeddingClient | None = None) -> None:
        self._session = session
        self._repo = NewsRepository(session)
        self._embedder = embedder or EmbeddingClient()
        #: Слова, которые в текущем потоке никого не называют. Заполняется
        #: прогоном: список зависит от того, о чём сегодня пишут.
        self._common: frozenset[str] = frozenset()

    async def run(self, limit: int = 2000) -> ClusterReport:
        """Разбирает новых кандидатов: отсеивает, считает векторы, сливает."""
        started = datetime.now(UTC)
        now = started
        candidates = await self._repo.window(
            hours=settings.news_cluster_window_h,
            # Прочитанные страницы тоже идут в сборку: чтение дополняет
            # кандидата, а не заменяет его решение.
            states=(NewsCandidateState.NEW, NewsCandidateState.FETCHED),
            limit=limit,
        )
        if not candidates:
            return ClusterReport(0, 0, 0, 0, 0, 0)

        kept, filtered = self._sift(candidates, now)
        if not kept:
            await self._session.commit()
            return ClusterReport(len(candidates), filtered, 0, 0, 0, 0)

        # Отбор записан, дальше — Qdrant и эмбеддинги на сотни кандидатов.
        # Держать транзакцию открытой всё это время нельзя.
        await release(self._session)

        await ensure_news_collection()
        self._common = common_names([named(candidate) for candidate in kept])
        vectors = await self._vectors(kept)
        report = await self._assemble(candidates, kept, filtered, vectors, now)
        await self._record(started, report)
        log.info("news_cluster_done", **report.as_dict())
        return report

    def _sift(
        self,
        candidates: list[NewsCandidate],
        now: datetime,
    ) -> tuple[list[NewsCandidate], int]:
        """Отсев без единого вызова модели; отказ пишется в самого кандидата.

        Возвращает выживших и число отсеянных — именно отсеянных, а не
        «всех остальных»: кандидат, который ждёт чтения или своей даты, не
        отказ, и считать его отказом значит испортить ту самую метрику, ради
        которой дешёвые фильтры и заведены.
        """
        kept: list[NewsCandidate] = []
        filtered = 0
        for candidate in candidates:
            reason = triage(candidate, now)
            if reason is None:
                kept.append(candidate)
                continue
            if reason in WAITING:
                # Не отказ: кандидат остаётся как есть и вернётся — когда
                # наступит его дата или когда его прочтут.
                continue
            candidate.reject_reason = reason
            # Именно FILTERED, а не REJECTED: на этого кандидата не потрачено
            # ни одной модели, и отношение одного к другому — мера того,
            # насколько хорошо работают дешёвые фильтры.
            candidate.state = NewsCandidateState.FILTERED
            filtered += 1
        return kept, filtered

    async def _vectors(self, kept: list[NewsCandidate]) -> list[list[float]]:
        """Векторы выживших — пачками."""
        texts = [_text(candidate) for candidate in kept]
        vectors: list[list[float]] = []
        for start in range(0, len(texts), EMBED_BATCH):
            vectors.extend(await self._embedder.embed(texts[start : start + EMBED_BATCH]))
        return vectors

    async def _assemble(
        self,
        seen: list[NewsCandidate],
        kept: list[NewsCandidate],
        filtered: int,
        vectors: list[list[float]],
        now: datetime,
    ) -> ClusterReport:
        """Раскладывает кандидатов по событиям, заводя новые при необходимости."""
        created = merged = copies = 0
        # По возрастанию даты: первым в событие попадает тот, кто сказал
        # раньше, и он же становится первоисточником.
        order = sorted(
            range(len(kept)),
            key=lambda index: kept[index].published_at or kept[index].first_seen_at,
        )
        for index in order:
            candidate, vector = kept[index], vectors[index]
            found = await self._nearest(candidate, vector, now)
            if found is None:
                await self._open(candidate, vector, now)
                created += 1
                continue
            event, score = found
            role = await self._join(event, candidate, vector, score, now)
            merged += 1
            copies += role == SYNDICATION

        await self._session.commit()
        return ClusterReport(
            seen=len(seen),
            rejected=filtered,
            embedded=len(kept),
            events_created=created,
            merged=merged,
            syndication=copies,
        )

    async def _record(self, started: datetime, report: ClusterReport) -> None:
        """Оставляет след прогона."""
        self._session.add(
            NewsRun(
                stage="cluster",
                started_at=started,
                finished_at=datetime.now(UTC),
                ok=True,
                # Расход на векторы идёт в дневной предел (`limits.budget`).
                stats={**report.as_dict(), "spent_usd": round(self._embedder.spent_usd, 6)},
            ),
        )
        await self._session.commit()
