"""Фоновые задачи входа через сторонние сервисы."""

from uuid import UUID

from app.core.db import session_factory
from app.core.jobs import tracked
from app.core.logging import get_logger
from app.core.tasks import broker
from app.features.auth.oauth_avatar import adopt_avatar
from app.features.users.models import User

log = get_logger(__name__)


@broker.task(task_name="auth.adopt_avatar")
@tracked("auth.adopt_avatar")
async def adopt_avatar_task(user_id: str, url: str) -> dict[str, object]:
    """Ставит фото профиля Яндекса или VK ID аватаром читателя."""
    async with session_factory() as session:
        adopted = await adopt_avatar(session, UUID(user_id), url)
    return {"adopted": adopted}


async def schedule_avatar(user: User, avatar_url: str | None) -> None:
    """Ставит в очередь перенос фото, если оно есть, а своего аватара нет.

    Вход задачу не ждёт: проверка картинки — секунды. Недоступный брокер
    вход не роняет — фото подтянется при следующем входе.
    """
    if not avatar_url or user.avatar_url:
        return
    try:
        await adopt_avatar_task.kiq(str(user.id), avatar_url)
    except Exception as exc:  # noqa: BLE001 — брокер не должен ронять вход
        log.warning("oauth_avatar_enqueue_failed", error=type(exc).__name__)
