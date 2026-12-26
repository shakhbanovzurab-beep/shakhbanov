"""Оценка событий: от «нашлось» до «решено».

Шаги 5–9 конвейера одним проходом: триаж, доказательная база, нормализация
участников, оценка, решение. Разделять их на отдельные задачи незачем — они
идут по одному событию и держатся друг за друга: без текста нечего разбирать,
без разбора нечего оценивать.

**Порядок здесь — это стоимость.** До дешёвой модели событие обязано пройти
отбор по числам, иначе разбирать придётся четыреста находок в сутки вместо
полусотни. До дорогой модели — не дойти вовсе: её на этом этапе нет.

Ничего не публикуется. Решение записывается в журнал, событие меняет
состояние, и на этом прогон заканчивается. Смысл этапа в том, чтобы человек
неделю смотрел на решения и сказал, согласен ли он с ними, — до того, как
появится что публиковать.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.features.news.entities import Registry, link
from app.features.news.entity_models import NewsEventEntity
from app.features.news.event_repository import EventRepository
from app.features.news.evidence import Research
from app.features.news.filters import freshness
from app.features.news.models import NewsDecisionLog, NewsEvent, NewsEvidence, NewsRun
from app.features.news.scoring import Score, Signals, assemble, decide, window
from app.features.news.session import release
from app.features.news.triage import Triage, Verdict
from app.shared.enums import NewsDecision, NewsEventState, SourceKind

log = get_logger(__name__)

#: Сколько событий оцениваем за прогон. Предел не про производительность, а
#: про деньги: каждое событие — это обращение к модели и несколько загрузок.
MAX_EVENTS: Final = 40

#: Ниже этой свежести событие до модели не доходит. Двое суток — предел
#: интереса, и на границе платить за разбор уже не за что.
MIN_FRESHNESS: Final = 0.12

#: Сколько знаков доказательства уходит в триаж.
TRIAGE_CHARS: Final = 2_500

#: Уровень источника, при котором событие достойно разбора само по себе.
#: Первоисточник, регулятор, лаборатория переднего края — да. Остальным нужен
#: второй голос.
PRIMARY_TIER: Final = 1

#: Окно, в котором ищется похожее прошлое событие. Месяц: новость, повторяющая
#: нашу собственную месячной давности, — это та же новость.
NOVELTY_DAYS: Final = 30


def _first_party(event: NewsEvent, actors: list[str]) -> bool:
    """Говорит ли официальный источник о себе.

    Различие видно только так: блог NVIDIA, объявляющий о продукте партнёра,
    формально первоисточник, а по существу пересказ. На живом потоке такие
    посты уезжали в публикацию по праву первоисточника, хотя действующим
    лицом в них была другая компания.
    """
    named = {name.strip().casefold() for name in actors}
    if not named:
        return False
    return any(
        member.candidate.source.kind in (SourceKind.OFFICIAL, SourceKind.REGULATOR)
        and member.candidate.source.org.strip().casefold() in named
        for member in event.members
    )


def _cosine(left: list[float], right: list[float]) -> float:
    """Косинус между векторами. Считается здесь, а не в Qdrant.

    Событий, которые мы решили писать, единицы в сутки — держать ради них
    отдельный фильтр в векторной базе дороже, чем перемножить несколько
    сотен чисел.
    """
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    norm = (sum(a * a for a in left) ** 0.5) * (sum(b * b for b in right) ** 0.5)
    return dot / norm if norm else 0.0


@dataclass(frozen=True, slots=True)
class JudgeReport:
    """Чем закончился прогон оценки."""

    seen: int
    skipped: int
    triaged: int
    refused: int
    published: int
    held: int
    rejected: int

    def as_dict(self) -> dict[str, object]:
        """Для записи в прогон и для журнала."""
        return {
            "seen": self.seen,
            "skipped": self.skipped,
            "triaged": self.triaged,
            "refused": self.refused,
            "published": self.published,
            "held": self.held,
            "rejected": self.rejected,
        }


def worth_asking(event: NewsEvent, now: datetime) -> bool:
    """Стоит ли тратить на событие модель.

    Отбор по числам перед первым платным шагом. Пропускаются те, у кого есть
    хоть один повод: авторитетный источник, независимое подтверждение или
    официальный анонс. Событие без единого повода — это одна заметка
    третьего эшелона, и разбирать её незачем.
    """
    if event.topic is None:
        return False
    if freshness(event.event_at or event.first_seen_at, now) < MIN_FRESHNESS:
        return False
    # Условия намеренно строже, чем кажется нужным. Первая редакция
    # пропускала любое событие второго эшелона и тем самым весь arXiv: на
    # живом потоке разбора удостаивались 88% находок. Одиночный препринт —
    # не новость, пока его никто не заметил.
    return (
        event.has_official
        or event.independent_orgs >= settings.news_min_orgs
        or event.best_tier == PRIMARY_TIER
    )


#: Наименьшая пауза между двумя оценками одного события. Оценка стоит вызова
#: модели, и событию, которому не хватило до порога, иначе пересматривали бы
#: числа каждым прогоном — а меняются они не от пересмотра, а от новых
#: доказательств. Полчаса — это «следующий прогон по расписанию».
RECHECK: Final = timedelta(minutes=30)


def _held_until(event: NewsEvent, now: datetime) -> datetime:
    """До какого часа событие лежит отложенным.

    Отложка кончается, когда закрывается окно подтверждения, — а окно
    отсчитывается от события, не от нас. Прежняя редакция ждала целое окно
    заново при каждой оценке: событию, до конца окна которому оставался час,
    назначалось ещё шесть, и на холодном старте вчерашний поток уезжал ждать
    до вечера.

    Ниже паузы отложка не опускается: окно могло закрыться до первой оценки, и
    без паузы такое событие пересматривалось бы каждым прогоном впустую.
    """
    closes = (event.event_at or event.first_seen_at) + window(event, now)
    return max(closes, now + RECHECK)


class Judge:
    """Оценка событий и решение по ним."""

    def __init__(self, session: AsyncSession, client: httpx.AsyncClient | None = None) -> None:
        self._session = session
        self._repo = EventRepository(session)
        self._research = Research(session, client)
        self._triage = Triage(session, client)

    async def run(self, limit: int = MAX_EVENTS) -> JudgeReport:
        """Оценивает события, которым пора, и записывает решения."""
        started = datetime.now(UTC)
        events = await self._repo.tracking(limit=limit * 4, now=started)
        if not events:
            return JudgeReport(0, 0, 0, 0, 0, 0, 0)

        registry = await Registry.load(self._session)
        await release(self._session)
        counts: dict[NewsDecision, int] = {}
        skipped = triaged = refused = 0

        for event in events:
            if triaged >= limit:
                break
            if not worth_asking(event, started):
                skipped += 1
                continue
            decision = await self._one(event, registry, started)
            # После каждого события, а не в конце: следующий разбор — это
            # снова поход к модели, и транзакция его не переживёт.
            await release(self._session)
            triaged += 1
            if decision is None:
                refused += 1
                continue
            counts[decision] = counts.get(decision, 0) + 1

        await self._session.commit()
        report = JudgeReport(
            seen=len(events),
            skipped=skipped,
            triaged=triaged,
            refused=refused,
            published=counts.get(NewsDecision.PUBLISH, 0),
            held=counts.get(NewsDecision.HOLD, 0),
            rejected=counts.get(NewsDecision.REJECT, 0),
        )
        await self._record(started, report)
        log.info("news_judge_done", **report.as_dict())
        return report

    async def _one(
        self,
        event: NewsEvent,
        registry: Registry,
        now: datetime,
    ) -> NewsDecision | None:
        """Одно событие: текст, разбор, оценка, решение."""
        gathered = await self._research.gather(event)
        await self._session.flush()
        if not gathered.enough:
            # Читать нечего: издатели закрылись или страницы без текста.
            # Это отказ шага, а не событию, — оно вернётся следующим прогоном.
            log.info("news_judge_no_evidence", event_id=str(event.id))
            return None

        verdict = await self._triage.run(event, await self._texts(event))
        if verdict is None:
            return None

        score = await self._score(event, verdict, registry, now)
        self._session.add_all(
            link(
                event,
                registry,
                actors=verdict.actors,
                subjects=verdict.subjects,
                existing=await self._links(event),
            ),
        )
        await self._session.flush()

        decision, reason = decide(event, verdict, score, now)
        self._apply(event, score, decision, reason, now)
        return decision

    async def _links(self, event: NewsEvent) -> list[NewsEventEntity]:
        """Связи события с участниками, уже записанные прежней оценкой.

        Явным запросом, а не через связь объекта: событие могло приехать из
        базы без загруженных связей, и обращение к ним посреди прогона
        уронило бы его.
        """
        stmt = select(NewsEventEntity).where(NewsEventEntity.event_id == event.id)
        return list((await self._session.scalars(stmt)).all())

    async def _texts(self, event: NewsEvent) -> list[tuple[str, str]]:
        """Доказательства в виде «кто сказал — что написано»."""
        stmt = (
            select(NewsEvidence.title, NewsEvidence.text)
            .where(NewsEvidence.event_id == event.id)
            # Первоисточник впереди: если модель увидит только часть, пусть
            # это будет часть от того, кто знает.
            .order_by(NewsEvidence.tier.asc(), NewsEvidence.published_at.asc())
        )
        rows = (await self._session.execute(stmt)).all()
        return [(title, text[:TRIAGE_CHARS]) for title, text in rows]

    async def _score(
        self,
        event: NewsEvent,
        verdict: Verdict,
        registry: Registry,
        now: datetime,
    ) -> Score:
        """Собирает оценку: часть чисел из базы, часть из векторов."""
        names = [*verdict.actors, *verdict.subjects] or list(event.names)
        signals = Signals(
            entity_importance=registry.importance(names),
            authority=await self._repo.trust_of(event),
            novelty=await self._novelty(event),
            trend=await self._repo.velocity(event.topic),
            evidence_orgs=await self._repo.evidence_orgs(event),
            related=await self._repo.related(event),
            first_party=_first_party(event, verdict.actors),
        )
        return assemble(event, verdict, signals, now)

    async def _novelty(self, event: NewsEvent) -> float:
        """Насколько событие ново на фоне того, что мы уже решили писать.

        Сравнение идёт с **нашим** выходом, а не с чужим потоком, и это не
        придирка. Первая редакция мерила расстояние до ближайшего события
        вообще — и отвергала почти всё: кластеризация нарочно держит похожие,
        но разные события врозь, поэтому у каждого есть близкий сосед. На
        живом потоке так отсеялось тринадцать событий из девятнадцати, включая
        те, о которых мы не писали ни строчки.

        Повод молчать — собственная статья недельной давности, а не чужая
        заметка о той же компании.
        """
        if event.centroid is None:
            return 1.0
        ours = await self._repo.chosen_centroids(days=NOVELTY_DAYS)
        if not ours:
            return 1.0
        nearest = max(_cosine(event.centroid, centroid) for centroid in ours)
        return round(max(0.0, 1.0 - nearest), 4)

    def _apply(
        self,
        event: NewsEvent,
        score: Score,
        decision: NewsDecision,
        reason: str,
        now: datetime,
    ) -> None:
        """Записывает решение в событие и в журнал.

        Журнал пишется всегда, включая отказы: вопрос «почему эта новость не
        вышла» задают именно про них, и ответом обязан быть снимок чисел.
        """
        event.confidence = score.confidence
        event.score = score.as_dict()
        if decision is NewsDecision.PUBLISH:
            # Этап наблюдения за решениями: состояние `ready` означает
            # «написали бы», а не «пишем». Письма ещё нет.
            event.state = NewsEventState.READY
            event.hold_until = None
        elif decision is NewsDecision.HOLD:
            event.state = NewsEventState.HELD
            event.hold_until = _held_until(event, now)
        else:
            event.state = NewsEventState.REJECTED
            event.reject_reason = reason
            event.hold_until = None

        self._session.add(
            NewsDecisionLog(
                event_id=event.id,
                decision=decision,
                reason=reason,
                score_snapshot=score.as_dict(),
                actor="machine",
            ),
        )

    async def _record(self, started: datetime, report: JudgeReport) -> None:
        """Оставляет след прогона."""
        self._session.add(
            NewsRun(
                stage="judge",
                started_at=started,
                finished_at=datetime.now(UTC),
                ok=True,
                # Расход на триаж идёт в дневной предел (`limits.budget`).
                stats={**report.as_dict(), "spent_usd": round(self._triage.spent_usd, 6)},
            ),
        )
        await self._session.commit()
