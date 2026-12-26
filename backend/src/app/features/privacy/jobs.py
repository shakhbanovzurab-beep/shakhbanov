"""Ежесуточная уборка персональных данных по срокам хранения (`retention.RULES`)."""

from datetime import UTC, datetime

from app.core.db import session_factory
from app.core.jobs import tracked
from app.core.logging import get_logger
from app.core.tasks import broker
from app.features.privacy.retention import purge

log = get_logger(__name__)


@broker.task(task_name="privacy.purge", schedule=[{"cron": "30 4 * * *"}])
@tracked("privacy.purge")
async def purge_expired() -> dict[str, object]:
    """Удаляет данные, срок хранения которых истёк.

    Журнал с числом строк по каждому правилу — та самая выгрузка из журнала
    событий, которую приказ Роскомнадзора № 179 требует прикладывать к акту
    об уничтожении при автоматизированной обработке.
    """
    async with session_factory() as session:
        removed = await purge(session, datetime.now(UTC))
    log.info("personal_data_purged", **removed)
    return {"removed": removed}
