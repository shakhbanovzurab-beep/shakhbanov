"""Зависимости эндпоинтов Leo: сервисы, кто обращается и с какой языковой версии."""

from typing import Annotated

from fastapi import Depends, Response

from app.core.config import settings
from app.core.db import session_factory
from app.core.deps import OptionalUserDep, RedisDep, SessionDep
from app.features.lab.service import LabService
from app.features.lab.sessions import SessionRegistry
from app.features.leo import errors
from app.features.leo.links import route_locale
from app.features.leo.schemas import (
    AskRequest,
)
from app.features.leo.service import LeoService, Viewer
from app.shared import anonymous
from app.shared.context import ContextDep


def get_service(session: SessionDep) -> LeoService:
    """Зависимость: сервис Leo на сессии запроса.

    Фабрика сессий передаётся отдельно: по ней инструменты агента получают
    собственные соединения и исполняются одновременно.
    """
    return LeoService(session, sessions=session_factory)


def get_lab(redis: RedisDep) -> LabService:
    """Зависимость: учебная среда — та же, что стоит за витриной `/lab`."""
    return LabService(sessions=SessionRegistry(redis))


ServiceDep = Annotated[LeoService, Depends(get_service)]
LabServiceDep = Annotated[LabService, Depends(get_lab)]


def _viewer(ctx: ContextDep, user: OptionalUserDep) -> Viewer:
    """Кто обратился: аккаунт или гость с идентификатором из cookie."""
    return Viewer(
        user_id=user.id if user else None,
        anonymous_id=ctx.anonymous_id,
    )


ViewerDep = Annotated[Viewer, Depends(_viewer)]


def ensure_guest_identity(response: Response, viewer: ViewerDep) -> Viewer:
    """Выдаёт гостю идентификатор, если браузер пришёл без него.

    Идентификатор назначает сервер и кладёт в httpOnly-cookie. Без этого шага
    первый визит остался бы «никем», а «никто» после починки владения диалогом
    не имеет права ни на один диалог — включая собственный.

    Это зависимость, а не вызов в теле обработчика, и в этом всё дело.
    Заголовки потокового ответа FastAPI собирает один раз — до того, как
    начнёт тянуть события из генератора: `response.headers.raw.extend(...)`
    выполняется сразу после запуска задачи-producer. Cookie, поставленная
    внутри генератора, в эту гонку не успевала, и `Set-Cookie` не уходил
    вовсе. Браузер оставался без опознавателя, на следующем вопросе получал
    свежего гостя, и собственный диалог становился ему чужим: поток падал с
    «Это чужой диалог» уже после того, как ответ был сгенерирован.

    Зависимости разбираются раньше сборки ответа, поэтому здесь cookie
    доезжает — и у потока, и у обычного ответа.
    """
    if viewer.is_known:
        return viewer
    fresh = anonymous.new_anonymous_id()
    anonymous.remember(response, fresh, secure=settings.is_production)
    return Viewer(anonymous_id=fresh)


KnownViewerDep = Annotated[Viewer, Depends(ensure_guest_identity)]


def _same_version(payload: AskRequest, ctx: ContextDep) -> AskRequest:
    """Вопрос со страницы той же языковой версии, что и обращение.

    Язык обращения — из явного `?locale=`, язык страницы — из её маршрута в
    снимке (`/en/...` — английская). Разойтись им значит, что интерфейс
    перепутал версию, и отвечать нельзя ни на одном из двух языков: ответ на
    языке обращения цитировал бы чужую страницу, на языке страницы — уехал бы
    в чужой диалог. Проверка стоит зависимостью, чтобы отказ ушёл кодом
    ответа ещё до того, как начнётся поток.
    """
    if payload.page is not None and route_locale(payload.page.route) != ctx.locale:
        raise errors.other_version(route_locale(payload.page.route))
    return payload


AskDep = Annotated[AskRequest, Depends(_same_version)]
