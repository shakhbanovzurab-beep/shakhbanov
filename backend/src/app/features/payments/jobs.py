"""Сверка незакрытых платежей с банком — страховка на случай потерянных уведомлений."""

from app.core.db import session_factory
from app.core.jobs import tracked
from app.core.logging import get_logger
from app.core.tasks import broker
from app.features.payments.config import payment_settings
from app.features.payments.reconcile import sweep

log = get_logger(__name__)


@broker.task(task_name="payments.reconcile", schedule=[{"cron": "*/10 * * * *"}])
@tracked("payments.reconcile")
async def reconcile_payments() -> dict[str, object]:
    """Опрашивает банк о платежах, по которым не пришло итоговое уведомление.

    Работает и при выключенном приёме платежей: платёж, начатый до
    выключения, обязан дойти до итога. Без терминала спрашивать некого.
    """
    if not payment_settings.configured:
        return {"skipped": "not_configured"}
    async with session_factory() as session:
        report = await sweep(session)
    log.info(
        "payments_reconciled", checked=report.checked, moved=report.moved, failed=report.failed
    )
    return {"checked": report.checked, "moved": report.moved, "failed": report.failed}
