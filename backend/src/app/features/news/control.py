"""Ручное вмешательство: то, без чего автономность опасна.

Машина решает по числам, и числа иногда ошибаются. Человек обязан уметь
вмешаться — иначе единственный доступный ему рычаг это общий выключатель, то
есть остановка всего из-за одной неудачной заметки.

Три действия, и каждое отвечает на свой случай.

**Отклонить событие** — решение принято неверно, писать об этом не надо.
Событие закрывается с причиной и не возвращается.

**Отозвать публикацию** — статья вышла и оказалась неверной. Она не
удаляется: `retracted_at` помечает её, и дальше человек дописывает блок
опровержения в файл. Тихое удаление хуже ошибки.

**Закрыть источник** — издание раз за разом приносит недостоверное. Чёрный
список в `news_source_trust` перекрывает ему путь целиком, и без этой ручки
он был бы полем, которое читается, но никем не заполняется.

Каждое действие записывается с именем того, кто его совершил: решение руками
тоже решение, и отличать его от машинного нужно, иначе метрика качества
машины считает чужие заслуги.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.features.news.draft_models import NewsPublication
from app.features.news.models import NewsDecisionLog, NewsEvent
from app.features.news.source_models import NewsSource, NewsSourceTrust
from app.features.users.models import User
from app.shared.enums import NewsDecision, NewsEventState

log = get_logger(__name__)


class Control:
    """Редакционные действия над тем, что сделала машина."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @property
    def session(self) -> AsyncSession:
        """Сессия запроса: по ней собирается ответ после вмешательства."""
        return self._session

    async def reject(self, event_id: UUID, actor: User, reason: str) -> NewsEvent:
        """Закрывает событие: писать о нём не надо.

        Причина обязательна и хранится: через месяц вопрос «почему эта новость
        не вышла» задают одинаково и к машинному отказу, и к человеческому.
        """
        event = await self._event(event_id)
        event.state = NewsEventState.REJECTED
        event.reject_reason = reason[:120]
        event.hold_until = None
        self._session.add(
            NewsDecisionLog(
                event_id=event.id,
                decision=NewsDecision.REJECT,
                reason=reason[:200],
                score_snapshot=dict(event.score or {}),
                actor=str(actor.id),
            ),
        )
        log.info("news_rejected_by_hand", event_id=str(event.id), actor=str(actor.id))
        return event

    async def retract(self, event_id: UUID, actor: User, reason: str) -> NewsPublication:
        """Помечает публикацию отозванной.

        Статья остаётся на месте: удалить её значит лишить читателя
        возможности узнать, что его ввели в заблуждение. Блок опровержения
        дописывается в файл — это правка материала, и делается она тем же
        путём, что и любая другая.
        """
        stmt = select(NewsPublication).where(NewsPublication.event_id == event_id)
        publication = (await self._session.scalars(stmt)).first()
        if publication is None:
            raise NotFoundError("публикации по этому событию нет")

        publication.retracted_at = datetime.now(UTC)
        publication.retraction_reason = reason[:1000]
        event = await self._event(event_id)
        event.state = NewsEventState.UPDATING
        log.warning(
            "news_retracted_by_hand",
            event_id=str(event_id),
            actor=str(actor.id),
        )
        return publication

    async def blacklist(self, source_id: UUID, actor: User, reason: str) -> NewsSourceTrust:
        """Закрывает источник целиком.

        Не удаление: строка остаётся, причина видна, и решение можно
        пересмотреть. Удалённый источник вернулся бы со следующим посевом, а
        закрытый — нет.
        """
        trust = await self._session.get(NewsSourceTrust, source_id)
        if trust is None:
            raise NotFoundError("источника нет")
        trust.blacklisted_at = datetime.now(UTC)
        trust.blacklist_reason = reason[:1000]
        log.warning("news_source_blacklisted", source=str(source_id), actor=str(actor.id))
        return trust

    async def restore(self, source_id: UUID, actor: User) -> NewsSourceTrust:
        """Возвращает источник в работу."""
        trust = await self._session.get(NewsSourceTrust, source_id)
        if trust is None:
            raise NotFoundError("источника нет")
        trust.blacklisted_at = None
        trust.blacklist_reason = None
        log.info("news_source_restored", source=str(source_id), actor=str(actor.id))
        return trust

    async def _event(self, event_id: UUID) -> NewsEvent:
        """Событие или отказ, если его нет."""
        event = await self._session.get(NewsEvent, event_id)
        if event is None:
            raise NotFoundError("события нет")
        return event

    async def sources(self) -> list[NewsSource]:
        """Реестр источников — для страницы, с которой их закрывают."""
        stmt = select(NewsSource).order_by(NewsSource.tier, NewsSource.name)
        return list((await self._session.scalars(stmt)).unique().all())
