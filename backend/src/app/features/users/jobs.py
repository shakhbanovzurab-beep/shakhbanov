"""Фоновые задачи кабинета."""

from app.core import mail
from app.core.db import session_factory
from app.core.jobs import tracked
from app.core.logging import get_logger
from app.core.tasks import broker
from app.features.users import digest

log = get_logger(__name__)


@broker.task(task_name="users.digest", schedule=[{"cron": "*/15 * * * *"}])
@tracked("users.digest")
async def send_digests() -> dict[str, object]:
    """Заводит выпуски дайджеста тем, у кого наступил их час, и отправляет очередь.

    Задача просыпается каждые четверть часа, а не раз в неделю: час отправки
    читатель выбирает сам и в своём часовом поясе, у части поясов сдвиг в
    полчаса и три четверти, а повторы после временного отказа почты ждут
    своей очереди здесь же. Стоимость холостого запуска — два запроса по
    частичным индексам.

    Без настроенной почты задача не заводит выпусков вовсе: иначе они
    закрывались бы как отправленные письма, которых не было.
    """
    if not mail.is_configured():
        return {"skipped": "smtp_not_configured"}
    async with session_factory() as session:
        report = await digest.run(session)
    return dict(report.as_dict())
