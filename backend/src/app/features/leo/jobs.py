"""Фоновые задачи агента Leo.

Состояние графа переживает перезапуск API — в этом и смысл чекпоинтера, — но
переживать его вечно не должно. Прерванный ход, к которому читатель не
вернулся за месяц, никому не нужен, а таблица чекпоинтов растёт с каждым
вопросом.

Уборка идёт по диалогам, а не по возрасту строк: у таблиц чекпоинтера нет
времени создания, зато у диалога есть `updated_at`, и он честнее — это момент,
когда с диалогом последний раз работали.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import session_factory
from app.core.jobs import tracked
from app.core.logging import get_logger
from app.core.tasks import broker
from app.features.leo.graph.checkpoint import forget
from app.features.leo.models import Conversation

log = get_logger(__name__)


async def stale(session: AsyncSession, cutoff: datetime) -> list[Conversation]:
    """Диалоги, с которыми не работали дольше срока.

    Вынесено из задачи, чтобы выборку можно было проверить: сама задача берёт
    сессию у приложения, и в тесте её не подменить.
    """
    rows = await session.scalars(select(Conversation).where(Conversation.updated_at < cutoff))
    return list(rows.all())


@broker.task(task_name="leo.purge_checkpoints", schedule=[{"cron": "15 4 * * *"}])
@tracked("leo.purge_checkpoints")
async def purge_checkpoints() -> dict[str, object]:
    """Снимает состояние графа со старых диалогов.

    Сам диалог остаётся: читатель вправе вернуться к переписке и через год.
    Уходит только незаконченный ход агента — доигрывать его всё равно уже
    некому.
    """
    cutoff = datetime.now(UTC) - timedelta(days=settings.leo_checkpoint_ttl_days)
    async with session_factory() as session:
        forgotten = await stale(session, cutoff)

    removed = await forget(forgotten)
    log.info("leo_checkpoints_purged", removed=removed, ttl_days=settings.leo_checkpoint_ttl_days)
    return {"removed": removed}
