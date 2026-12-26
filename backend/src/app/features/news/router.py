"""Эндпоинты новостной машины: только чтение, только для редакции.

Публичной части нет и на этапе наблюдения быть не должно: ничего не
публикуется, а сырой поток находок — не материал для читателя.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.deps import EditorUserDep, SessionDep
from app.core.errors import NotFoundError
from app.features.news.control import Control
from app.features.news.schemas import (
    CandidateRow,
    DiscoveryStatus,
    DraftRow,
    EventRow,
    FeedRow,
    Intervention,
    PublicationRow,
    SourceRow,
)
from app.features.news.views import NewsView

router = APIRouter(prefix="/admin/news", tags=["news"])


def get_view(session: SessionDep) -> NewsView:
    """Зависимость: чтение состояния машины на сессии запроса."""
    return NewsView(session)


ViewDep = Annotated[NewsView, Depends(get_view)]


@router.get("/status", summary="Состояние новостной машины")
async def status(view: ViewDep, _: EditorUserDep) -> DiscoveryStatus:
    """Жива ли машина, сколько нашла за сутки и на какие темы."""
    return await view.status()


@router.get("/sources", summary="Реестр источников")
async def sources(view: ViewDep, _: EditorUserDep) -> list[SourceRow]:
    """Кто имеет право быть услышанным и с каким доверием."""
    return await view.sources()


@router.get("/feeds", summary="Каналы обнаружения")
async def feeds(view: ViewDep, _: EditorUserDep) -> list[FeedRow]:
    """Ленты и карты сайта: когда опрашивались и что при этом сломалось."""
    return await view.feeds()


@router.get("/events", summary="События")
async def events(
    view: ViewDep,
    _: EditorUserDep,
    hours: Annotated[int, Query(ge=1, le=168)] = 48,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[EventRow]:
    """Во что сложились находки: событие, а не список статей о нём."""
    return await view.events(hours=hours, limit=limit)


@router.get("/drafts", summary="Черновики")
async def drafts(
    view: ViewDep,
    _: EditorUserDep,
    hours: Annotated[int, Query(ge=1, le=336)] = 72,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[DraftRow]:
    """Что машина написала — вместе с разбором на утверждения.

    Утверждения показываются рядом с текстом не для полноты: вопрос «на чём
    держится эта фраза» задают и к вышедшей статье.
    """
    return await view.drafts(hours=hours, limit=limit)


@router.get("/publications", summary="Выпущенное")
async def publications(
    view: ViewDep,
    _: EditorUserDep,
    hours: Annotated[int, Query(ge=1, le=720)] = 168,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[PublicationRow]:
    """Что машина выпустила, сколько раз правила и не отозвано ли что-нибудь."""
    return await view.publications(hours=hours, limit=limit)


def get_control(session: SessionDep) -> Control:
    """Зависимость: редакционные действия на сессии запроса."""
    return Control(session)


ControlDep = Annotated[Control, Depends(get_control)]


@router.post("/events/{event_id}/reject", summary="Отклонить событие")
async def reject_event(
    event_id: UUID,
    body: Intervention,
    control: ControlDep,
    editor: EditorUserDep,
) -> EventRow:
    """Закрывает событие руками: писать о нём не надо.

    Машина решает по числам, и числа иногда ошибаются. Без этой ручки
    единственный доступный человеку рычаг — общий выключатель, то есть
    остановка всего из-за одной неудачной заметки.
    """
    event = await control.reject(event_id, editor, body.reason)
    return await _one_event(control, event.id)


@router.post("/events/{event_id}/retract", summary="Отозвать публикацию")
async def retract_event(
    event_id: UUID,
    body: Intervention,
    control: ControlDep,
    editor: EditorUserDep,
) -> PublicationRow:
    """Помечает публикацию отозванной.

    Статья остаётся на месте: удалить её значит лишить читателя возможности
    узнать, что его ввели в заблуждение. Блок опровержения дописывается в
    файл — это правка материала, и делается она обычным путём.
    """
    publication = await control.retract(event_id, editor, body.reason)
    return PublicationRow.model_validate(publication)


@router.post("/sources/{source_id}/blacklist", summary="Закрыть источник")
async def blacklist_source(
    source_id: UUID,
    body: Intervention,
    control: ControlDep,
    editor: EditorUserDep,
) -> SourceRow:
    """Закрывает источник целиком: он перестаёт читаться."""
    await control.blacklist(source_id, editor, body.reason)
    return await _one_source(control, source_id)


@router.post("/sources/{source_id}/restore", summary="Вернуть источник")
async def restore_source(
    source_id: UUID,
    control: ControlDep,
    editor: EditorUserDep,
) -> SourceRow:
    """Возвращает закрытый источник в работу."""
    await control.restore(source_id, editor)
    return await _one_source(control, source_id)


@router.get("/candidates", summary="Найденное")
async def candidates(
    view: ViewDep,
    _: EditorUserDep,
    hours: Annotated[int, Query(ge=1, le=168)] = 24,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[CandidateRow]:
    """Поток находок за окно — то, по чему видно, разумно ли машина смотрит."""
    return await view.candidates(hours=hours, limit=limit)


async def _one_event(control: Control, event_id: UUID) -> EventRow:
    """Событие после вмешательства — тем же видом, что и в списке."""
    view = NewsView(control.session)
    for row in await view.events(hours=336, limit=500):
        if row.id == event_id:
            return row
    raise NotFoundError("события нет")


async def _one_source(control: Control, source_id: UUID) -> SourceRow:
    """Источник после вмешательства."""
    view = NewsView(control.session)
    for row in await view.sources():
        if row.id == source_id:
            return row
    raise NotFoundError("источника нет")
