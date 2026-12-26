"""Сборка событий: к какому событию относится кандидат и как событие пополняется.

Сопоставление идёт двумя условиями сразу — близостью векторов и общими
именами; почему так, сказано в заголовке `cluster.py`.
"""

import collections
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

from qdrant_client.models import DatetimeRange, FieldCondition, Filter, PointStruct
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.vectors import NEWS_EVENTS_COLLECTION, get_qdrant
from app.features.news.filters import identifying, is_syndication, topic_of
from app.features.news.models import NewsCandidate, NewsEvent, NewsEventMember
from app.shared.enums import NewsCandidateState, NewsEventState, SourceKind

#: Роли участника события.
PRIMARY: Final = "primary"
CORROBORATING: Final = "corroborating"
SYNDICATION: Final = "syndication"


#: Сколько ближайших событий смотреть. Больше десяти незачем: если верного
#: нет в первой десятке по близости, его нет вовсе.
NEIGHBOURS: Final = 10


def named(candidate: NewsCandidate) -> str:
    """Текст, из которого берутся имена: заголовок вместе с лидом."""
    return f"{candidate.title} {candidate.summary or ''}"


def _weight(tier: int) -> float:
    """Вклад участника в центроид.

    Первоисточник тянет кластер к себе сильнее пересказа: событие — это то,
    что сказал тот, кто знает, а не то, как это переписали.
    """
    return {1: 1.0, 2: 0.7, 3: 0.4}.get(tier, 0.2)


def _blend(centroid: list[float], weight: float, vector: list[float], added: float) -> list[float]:
    """Новый центроид: взвешенное среднее прежнего и добавленного."""
    total = weight + added
    return [(old * weight + new * added) / total for old, new in zip(centroid, vector, strict=True)]


class EventMembership:
    """Поиск события для кандидата, заведение нового и пополнение найденного."""

    _session: AsyncSession
    #: Слова, которые в текущем потоке никого не называют; заполняет прогон.
    _common: frozenset[str]

    async def _nearest(
        self,
        candidate: NewsCandidate,
        vector: list[float],
        now: datetime,
    ) -> tuple[NewsEvent, float] | None:
        """Событие, к которому относится кандидат, и близость к нему.

        Обе проверки обязательны — см. заголовок модуля. Когда имён нет ни у
        одной стороны, вторая проверка не работает, и тогда требуется
        близость выше обычной: иначе всё «лаборатория выпустила модель»
        слипается в одно событие.
        """
        window = now - timedelta(hours=settings.news_cluster_window_h)
        hits = await get_qdrant().query_points(
            collection_name=NEWS_EVENTS_COLLECTION,
            query=vector,
            limit=NEIGHBOURS,
            query_filter=Filter(
                must=[FieldCondition(key="seen_at", range=DatetimeRange(gte=window))],
            ),
        )
        mine = identifying(named(candidate), self._common)
        for hit in hits.points:
            if hit.score < settings.news_merge_cosine:
                break
            event = await self._loaded(UUID(str(hit.id)))
            if event is None or event.state is NewsEventState.REJECTED:
                continue
            if self._matches(event, candidate, mine, hit.score):
                return event, hit.score
        return None

    def _matches(
        self,
        event: NewsEvent,
        candidate: NewsCandidate,
        mine: set[str],
        score: float,
    ) -> bool:
        """То же ли это событие.

        Два материала одного издания — почти всегда две разные новости, а не
        подтверждение: подтверждать себя нельзя. Внутри одной организации «то
        же событие» означает ровно одно — перепечатку того же текста, и
        проверяется это прямо, а не через близость.

        Порог по близости для этого не годится, и это измерено: две разные
        статьи arXiv про облегчённое слияние поляризационных данных дают
        0.936, две разные статьи про предиктивное управление — 0.946. Любой
        порог, пропускающий настоящее повторение, пропустит и их.
        """
        mine_text = named(candidate)
        same_org = [
            member
            for member in event.members
            if member.candidate.source.org == candidate.source.org
        ]
        if same_org:
            return any(is_syndication(mine_text, named(member.candidate)) for member in same_org)

        theirs = set(event.names)
        if mine & theirs:
            return True
        # Имён нет ни у одной стороны: вторая проверка не работает, и одной
        # близости мало — «лаборатория выпустила модель» похоже на себя же.
        return (not mine or not theirs) and score >= settings.news_merge_cosine_blind

    async def _loaded(self, event_id: UUID) -> NewsEvent | None:
        """Событие вместе с участниками.

        Участники грузятся сразу, а не по обращению: роль нового кандидата
        определяется сравнением со всеми уже вошедшими, и ленивая загрузка
        здесь означала бы обращение к базе изнутри разбора — то самое, за что
        SQLAlchemy бросает `MissingGreenlet`.

        Запросом, а не `session.get`: тот отдаёт объект из памяти сессии, если
        он там уже есть, и указания о загрузке при этом не применяет. Пока
        событие заводилось тем же прогоном, это работало по случайности —
        участники оказывались загруженными сами. Событие, прочитанное из базы
        после перезапуска, той случайности лишено.
        """
        stmt = (
            select(NewsEvent)
            .options(
                selectinload(NewsEvent.members)
                .joinedload(NewsEventMember.candidate)
                .joinedload(NewsCandidate.source),
            )
            .where(NewsEvent.id == event_id)
            .execution_options(populate_existing=True)
        )
        return (await self._session.scalars(stmt)).unique().first()

    async def _open(self, candidate: NewsCandidate, vector: list[float], now: datetime) -> None:
        """Заводит событие с этим кандидатом в роли первоисточника."""
        official = candidate.source.kind in (SourceKind.OFFICIAL, SourceKind.REGULATOR)
        event = NewsEvent(
            title=candidate.title,
            topic=topic_of(f"{candidate.title} {candidate.summary or ''}"),
            state=NewsEventState.TRACKING,
            event_at=candidate.published_at,
            first_seen_at=candidate.first_seen_at,
            independent_orgs=1,
            best_tier=candidate.source.tier,
            has_official=official,
            centroid=vector,
            names=sorted(identifying(named(candidate), self._common)),
            members_count=1,
        )
        event.members.append(
            NewsEventMember(candidate=candidate, role=PRIMARY, similarity=1.0),
        )
        self._session.add(event)
        candidate.state = NewsCandidateState.CLUSTERED
        await self._session.flush()
        await self._remember(event, vector, now)

    async def _join(
        self,
        event: NewsEvent,
        candidate: NewsCandidate,
        vector: list[float],
        score: float,
        now: datetime,
    ) -> str:
        """Добавляет кандидата к событию и пересчитывает его признаки."""
        role = await self._role(event, candidate)
        event.members.append(
            NewsEventMember(candidate=candidate, role=role, similarity=score),
        )
        candidate.state = NewsCandidateState.CLUSTERED

        if role != SYNDICATION:
            weight = sum(_weight(member.candidate.source.tier) for member in event.members[:-1])
            added = _weight(candidate.source.tier)
            if event.centroid is not None and weight > 0:
                event.centroid = _blend(event.centroid, weight, vector, added)

        event.members_count = len(event.members)
        event.best_tier = min(event.best_tier, candidate.source.tier)
        event.has_official = event.has_official or candidate.source.kind in (
            SourceKind.OFFICIAL,
            SourceKind.REGULATOR,
        )
        orgs = {
            member.candidate.source.org for member in event.members if member.role != SYNDICATION
        }
        event.independent_orgs = len(orgs)
        if event.independent_orgs > 1 and event.corroborated_at is None:
            event.corroborated_at = datetime.now(UTC)
        if event.event_at is None or (
            candidate.published_at is not None and candidate.published_at < event.event_at
        ):
            event.event_at = candidate.published_at
        await self._session.flush()
        if event.centroid is not None:
            # Обязательно: поиск идёт по вектору в Qdrant, а не по колонке в
            # базе. Обновив одну базу, мы пересчитали бы центроид впустую —
            # следующий кандидат сравнивался бы с исходным вектором события.
            await self._remember(event, event.centroid, now)
        return role

    async def _role(self, event: NewsEvent, candidate: NewsCandidate) -> str:
        """Чем кандидат является для события.

        Перепечатка не подтверждение. Отличить её от своей заметки о том же
        можно дёшево — по доле общих слов, — и это единственное, для чего
        лексическая мера здесь годится.
        """
        mine = f"{candidate.title} {candidate.summary or ''}"
        for member in event.members:
            other = member.candidate
            if other.id == candidate.id:
                continue
            if is_syndication(mine, f"{other.title} {other.summary or ''}"):
                return SYNDICATION
        return CORROBORATING

    async def _remember(self, event: NewsEvent, vector: list[float], now: datetime) -> None:
        """Кладёт центроид события в Qdrant."""
        await get_qdrant().upsert(
            collection_name=NEWS_EVENTS_COLLECTION,
            points=[
                PointStruct(
                    id=str(event.id),
                    vector=vector,
                    payload={"seen_at": now.isoformat(), "topic": event.topic or ""},
                ),
            ],
        )


def independence(event: NewsEvent) -> collections.Counter[str]:
    """Кто подтверждает событие — по организациям, а не по доменам.

    Пять изданий одной группы, перепечатавших друг друга, дают один голос.
    Наивный подсчёт по доменам здесь даёт ложную уверенность, и именно это
    место чаще всего реализуют неправильно.
    """
    return collections.Counter(
        member.candidate.source.org for member in event.members if member.role != SYNDICATION
    )
