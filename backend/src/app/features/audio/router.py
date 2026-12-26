"""Лента меток озвучки: единственное, что слайс отдаёт по HTTP.

Сама дорожка едет с CDN обычным `<audio src>`, и посредник ей не нужен. Метки
иначе: их читает `fetch`, а это кросс-доменный запрос, которому нужен CORS на
стороне хранилища. Полагаться на настройку бакета здесь нельзя — её отсутствие
не ломает ничего заметного, просто у проигрывателя молча пропадает подсветка и
переход по щелчку, то есть ровно то, ради чего всё делалось.

Поэтому метки отдаёт свой домен и своя база. Адрес содержит отпечаток текста,
и ответ по нему неизменен: правка статьи даёт другой отпечаток и другой адрес.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response

from app.core.deps import SessionDep
from app.features.audio.reading import cues_for
from app.features.audio.schemas import AudioCues

router = APIRouter(prefix="/audio", tags=["audio"])

#: Ответ неизменен: отпечаток стоит в адресе, и другая версия живёт по другому.
_CACHE_CONTROL = "public, max-age=31536000, immutable"


@router.get("/{audio_id}/cues", summary="Метки времени по предложениям")
async def get_cues(
    audio_id: UUID,
    session: SessionDep,
    response: Response,
    v: Annotated[str, Query(min_length=8, max_length=64, description="Отпечаток текста")],
) -> AudioCues:
    """Метки текущей версии дорожки.

    Отпечаток обязателен и сверяется. Страница статьи живёт в кэше минутами, и
    без сверки читатель, открывший её до пересборки озвучки, получил бы старый
    файл с новыми метками — подсветка съехала бы на всю статью. Несовпадение
    отвечает 404: слушать можно и без подсветки, а вот подсвечивать не то
    нельзя.
    """
    cues = await cues_for(session, audio_id, v)
    response.headers["Cache-Control"] = _CACHE_CONTROL
    return cues
