"""Пауза перед повторным письмом события, которое не написалось.

Проваленный черновик возвращал событие в отслеживание без срока. Следующая
оценка снова решала «писать», письмо снова платило автору и проверяющему — и
снова проваливалось на тех же доказательствах. Замер 12 октября: событие
NVIDIA с OCP Summit писалось трижды за день, а когда цепочка пошла раз в пять
минут, цикл стал бы стоить около семидесяти центов в час на одно событие.

Повтор нужен — доказательств со временем становится больше, — но не сразу:
пауза растёт вдвое с каждым провалом, а через `news_max_tracking_h` событие
выпадает из отслеживания само.
"""

from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.draft_models import NewsDraft
from app.features.news.models import NewsEvent
from app.shared.enums import NewsDraftState, NewsEventState

#: Пауза после первого провала. Два часа — за это время выходят подтверждения
#: и уточнения, которых не хватило письму.
FIRST_PAUSE: Final = timedelta(hours=2)

#: Дольше незачем: событие старше двух суток из отслеживания выпадает само.
MAX_PAUSE: Final = timedelta(hours=24)


async def step_back(session: AsyncSession, event: NewsEvent, now: datetime | None = None) -> None:
    """Откладывает событие после проваленного черновика: 2, 4, 8… часов."""
    failed = await session.scalar(
        select(func.count())
        .select_from(NewsDraft)
        .where(NewsDraft.event_id == event.id, NewsDraft.state == NewsDraftState.FAILED),
    )
    pause = min(FIRST_PAUSE * 2 ** max(0, int(failed or 1) - 1), MAX_PAUSE)
    event.state = NewsEventState.HELD
    event.hold_until = (now or datetime.now(UTC)) + pause
