"""Извещения об аккаунте: владельцу — о новом читателе, читателю — о безопасности."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.telegram_events import Person, report_new_user
from app.features.notifications.service import NotificationService
from app.features.users.models import User
from app.shared.enums import NotificationKind

log = get_logger(__name__)


async def announce_new_user(user: User) -> None:
    """Сообщает владельцу о новом читателе.

    Функция модуля, а не метод сервиса: сервису она ничего не должна, а
    `AuthService` и без неё держится у потолка в двадцать методов.
    """
    log.info("user_registered", user_id=str(user.id))
    await report_new_user(
        person=Person(name=user.display_name, email=user.email, locale=user.locale.value),
    )


async def notify_security(session: AsyncSession, user: User, what: str) -> None:
    """Сообщает читателю о событии безопасности его аккаунта.

    Функция модуля, а не метод сервиса: извещать нужно из разных мест — смены
    пароля, включения и выключения второго фактора, выпуска резервных кодов,
    подключения стороннего сервиса, — и все они про одно и то же событие
    «способ входа изменился».

    Уведомление, а не письмо: письмо о смене пароля читатель уже получает
    отдельно, а вот включённый кем-то второй фактор он должен увидеть там,
    куда смотрит каждый день.
    """
    await NotificationService(session).notify(
        user.id,
        NotificationKind.ACCOUNT,
        payload={"excerpt": what},
    )
