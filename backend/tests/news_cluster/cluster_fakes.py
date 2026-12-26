"""Поток понарошку: векторы, эмбеддер, источники и кандидаты."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.features.news.models import NewsCandidate, NewsEvent
from app.features.news.source_models import NewsFeed, NewsSource, NewsSourceTrust
from app.shared.enums import FeedKind, NewsCandidateState, SourceKind

# Отсчёт от текущего часа, а не от календарной даты: сборка читает кандидатов
# в окне от настоящего `now()`, и зашитое число превращает тест в бомбу
# замедленного действия — он падает через неделю после написания, ничего не
# сломав в самой машине.
NOW = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)


def _unit(values: object) -> list[float]:
    """Вектор единичной длины: сравнивать направления, а не масштаб."""
    assert isinstance(values, list)
    numbers = [float(item) for item in values]
    length = sum(item * item for item in numbers) ** 0.5
    return [item / length for item in numbers] if length else numbers


def vec(*head: float) -> list[float]:
    """Вектор заданной части и нулей до настоящей размерности.

    Размерность берётся из настройки, а не подменяется: коллекция в тесте
    создаётся тем же кодом, что и в проде, и расхождение поймалось бы только
    там.
    """
    return [*head, *([0.0] * (settings.news_embedding_dim - len(head)))]


class _Embedder:
    """Эмбеддинги понарошку: вектор задаётся текстом, а не моделью."""

    def __init__(self, table: dict[str, list[float]]) -> None:
        self._table = table
        self.calls = 0
        self.spent_usd = 0.0

    async def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        del model
        self.calls += 1
        return [self._match(text) for text in texts]

    def _match(self, text: str) -> list[float]:
        """Вектор по заголовку: в вектор уходит заголовок вместе с лидом."""
        for title, vector in self._table.items():
            if text.startswith(title):
                return vector
        raise KeyError(text)


async def _events(session: AsyncSession) -> list[NewsEvent]:
    """События вместе с участниками — в порядке появления."""
    stmt = (
        select(NewsEvent).options(selectinload(NewsEvent.members)).order_by(NewsEvent.first_seen_at)
    )
    return list((await session.scalars(stmt)).unique().all())


async def _source(
    session: AsyncSession,
    *,
    domain: str,
    org: str,
    tier: int = 2,
    kind: SourceKind = SourceKind.MEDIA,
    blacklisted: bool = False,
) -> NewsFeed:
    """Источник с лентой."""
    trust = NewsSourceTrust(authority=0.8)
    if blacklisted:
        trust.blacklisted_at = NOW
    source = NewsSource(
        domain=domain,
        name=org,
        kind=kind,
        tier=tier,
        org=org,
        language="en",
        topics=["ai"],
        trust=trust,
    )
    feed = NewsFeed(source=source, kind=FeedKind.RSS, url=f"https://{domain}/feed")
    session.add(feed)
    await session.flush()
    return feed


async def _candidate(
    session: AsyncSession,
    feed: NewsFeed,
    *,
    title: str,
    summary: str = "",
    at: datetime = NOW,
) -> NewsCandidate:
    """Кандидат в том виде, в каком его оставляет обнаружение."""
    candidate = NewsCandidate(
        feed_id=feed.id,
        source_id=feed.source_id,
        url=f"https://{feed.source.domain}/{abs(hash(title))}",
        url_hash=f"{abs(hash(title)):064d}"[:64],
        title=title,
        # Лид по умолчанию повторяет заголовок: так выглядит кандидат, которого
        # уже прочли. Пустой лид означает «ещё не читали» и проверяется
        # отдельно.
        summary=summary or title,
        language="en",
        published_at=at,
        first_seen_at=at,
        text_hash=f"{abs(hash(title + summary)):064d}"[:64],
        state=NewsCandidateState.NEW,
    )
    session.add(candidate)
    await session.flush()
    return candidate
