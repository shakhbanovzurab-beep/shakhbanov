"""Шаг 18 конвейера: что случилось с новостью после выпуска.

История не кончается публикацией. Событие подтверждается, уточняется,
опровергается, и издание обязано уметь ошибаться **вслух**: опровергнутая
статья не удаляется, а получает блок опровержения наверху. Тихое удаление
хуже самой ошибки — оно лишает читателя возможности узнать, что его ввели в
заблуждение, и делает это молча.

Следим трое суток. Дольше незачем: опровержение, не появившееся за это время,
почти наверняка не появится, а слежка за всем опубликованным вечно означала
бы ежедневный обход растущего списка.

Признак опровержения берётся из слов источника, а не из модели. Издание,
отзывающее материал, говорит об этом прямо — «retracted», «опровергает»,
«correction», — и распознать это можно счётом. Модель понадобится тогда,
когда потребуется отличить опровержение от уточнения; пока такой задачи нет.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import get_logger
from app.core.telegram import deliver
from app.features.news.draft_models import NewsPublication
from app.features.news.evidence import Research
from app.features.news.models import NewsCandidate, NewsEvent, NewsEventMember, NewsRun
from app.features.news.session import release
from app.shared.enums import NewsEventState

log = get_logger(__name__)

#: Сколько следим за выпущенным.
WATCH: Final = timedelta(hours=72)

#: Слова, которыми издание говорит, что берёт свои слова назад. Список
#: намеренно узкий: «уточняет» и «дополняет» опровержением не являются, а
#: спутать их значит снять с публикации верную статью.
_RETRACTION_RE: Final = re.compile(
    r"\b(retracted|retraction|withdrew|withdrawn|debunked|"
    r"опроверг\w*|отозва\w*|опровержение)\b",
    re.IGNORECASE,
)

#: Уровень источника, чьему опровержению верим без второго голоса.
TRUSTED_TIER: Final = 2


@dataclass(frozen=True, slots=True)
class MonitorReport:
    """Чем закончился обход выпущенного."""

    watched: int
    retracted: int
    grown: int

    def as_dict(self) -> dict[str, object]:
        """Для записи в прогон и для журнала."""
        return {"watched": self.watched, "retracted": self.retracted, "grown": self.grown}


def looks_retracted(text: str) -> bool:
    """Говорит ли текст, что материал отозван."""
    return bool(_RETRACTION_RE.search(text))


class Monitor:
    """Слежение за выпущенным."""

    def __init__(self, session: AsyncSession, client: httpx.AsyncClient | None = None) -> None:
        self._session = session
        self._research = Research(session, client)

    async def run(self, now: datetime | None = None) -> MonitorReport:
        """Обходит выпущенное за окно слежения."""
        started = now or datetime.now(UTC)
        watched = await self._watched(started)
        if not watched:
            return MonitorReport(0, 0, 0)

        retracted = grown = 0
        for publication in watched:
            event = await self._loaded(publication.event_id)
            if event is None:
                continue
            fresh = await self._grown(event)
            grown += fresh
            if await self._retracted(event, publication, started):
                retracted += 1
            # Каждая проверка — поход по чужим страницам; транзакция между
            # ними не держится.
            await release(self._session)

        await self._session.commit()
        report = MonitorReport(watched=len(watched), retracted=retracted, grown=grown)
        await self._record(started, report)
        log.info("news_monitor_done", **report.as_dict())
        return report

    async def _loaded(self, event_id: UUID) -> NewsEvent | None:
        """Событие вместе с участниками.

        Участники грузятся сразу: по ним собираются доказательства и ищется
        опровержение, а ленивая загрузка означала бы обращение к базе изнутри
        разбора — то самое, за что SQLAlchemy бросает `MissingGreenlet`.

        Запросом, а не `session.get`: тот возвращает объект из памяти сессии,
        если он там уже есть, и указания о загрузке при этом не применяет.
        Ошибка от этого появляется не там, где написана, а там, где событие
        случайно оказалось в сессии раньше.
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

    async def _watched(self, now: datetime) -> list[NewsPublication]:
        """Публикации, за которыми ещё следим."""
        stmt = select(NewsPublication).where(
            NewsPublication.published_at >= now - WATCH,
            NewsPublication.retracted_at.is_(None),
        )
        return list((await self._session.scalars(stmt)).unique().all())

    async def _grown(self, event: NewsEvent) -> int:
        """Собирает доказательства по участникам, появившимся после выпуска.

        История продолжается: к событию прибавляются новые заметки, и их текст
        нужен и для опровержения, и для будущего уточнения статьи.
        """
        report = await self._research.gather(event)
        return report.gathered

    async def _retracted(
        self,
        event: NewsEvent,
        publication: NewsPublication,
        now: datetime,
    ) -> bool:
        """Появилось ли опровержение; если да — помечает публикацию.

        Верим только заметному изданию: «опровергают» в заголовке блога без
        имени — не повод снимать материал, а повод посмотреть человеку.
        """
        stmt = (
            select(NewsCandidate)
            .options(selectinload(NewsCandidate.source))
            .join(NewsEventMember, NewsEventMember.candidate_id == NewsCandidate.id)
            .where(NewsEventMember.event_id == event.id)
        )
        for candidate in (await self._session.scalars(stmt)).unique().all():
            text = f"{candidate.title} {candidate.summary or ''}"
            if not looks_retracted(text):
                continue
            if candidate.source.tier > TRUSTED_TIER:
                log.info("news_retraction_unverified", event_id=str(event.id))
                continue

            publication.retracted_at = now
            publication.retraction_reason = candidate.title[:500]
            event.state = NewsEventState.UPDATING
            log.warning(
                "news_retracted",
                event_id=str(event.id),
                source=candidate.source.name,
            )
            await deliver(
                f"Новость отозвана источником: «{event.title[:120]}». "
                f"Основание: {candidate.source.name} — «{candidate.title[:160]}». "
                "Статья требует блока опровержения: поле correction (date, wrong, "
                f"right) в обоих файлах {publication.ru_path}, сдвинуть updated, "
                "затем deploy/scripts/publish.sh (N-02).",
            )
            return True
        return False

    async def _record(self, started: datetime, report: MonitorReport) -> None:
        """Оставляет след прогона."""
        self._session.add(
            NewsRun(
                stage="monitor",
                started_at=started,
                finished_at=datetime.now(UTC),
                ok=True,
                stats=report.as_dict(),
            ),
        )
        await self._session.commit()
