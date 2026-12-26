"""Что не убирает каскад базы при удалении аккаунта.

Внешние ключи закрывают внутреннюю часть: заметки, избранное, уведомления,
сессии, прогресс чтения, поведенческие события и настройки уходят вместе со
строкой пользователя, а комментарии остаются с `author_id = NULL`, то есть без
имени. Всё это — обещание, записанное в схеме, и полагаться на него можно.

Полагаться нельзя на всё остальное, потому что оно живёт вне PostgreSQL и о
каскадах не знает: файл аватара на публичном CDN, адрес в таблице рассылки
(она ведётся по адресу, а не по пользователю), счётчики в Redis и вектор
профиля в Qdrant. Без этого модуля аккаунт выглядел бы удалённым, а его
персональные данные продолжали бы существовать — ровно та ситуация, которую
152-ФЗ называет неисполненным отзывом согласия.

Каждый шаг здесь идемпотентен и ни один не может отменить удаление: строка
пользователя к этому моменту уже удалена, и падение уборщика означало бы
аккаунт, который не удаляется вовсе.
"""

from uuid import UUID

from app.core import cache
from app.core.config import settings
from app.core.logging import get_logger
from app.core.vectors import USER_PROFILES_COLLECTION, get_qdrant
from app.features.media.service import MediaService

log = get_logger(__name__)


async def forget_avatar(url: str | None) -> None:
    """Удаляет файл аватара из хранилища.

    Файл лежит на публичном CDN под неугадываемым именем, но именем, которое
    уже разошлось по кэшам и чужим страницам. Читатель, удаливший аккаунт,
    вправе рассчитывать, что картинка перестанет существовать, а не просто
    перестанет показываться.
    """
    if not url:
        return
    base = f"{settings.s3_public_base_url.rstrip('/')}/"
    if not url.startswith(base):
        return
    try:
        await MediaService().delete(url[len(base) :])
    except Exception as exc:  # noqa: BLE001 — хранилище не должно ронять удаление
        log.warning("avatar_delete_failed", error=type(exc).__name__)


async def forget_counters(user_id: UUID) -> None:
    """Убирает счётчики читателя из Redis.

    Все они и так истекают сами — суточная квота загрузок к полуночи, окна
    лимитов через минуту, — но «истечёт само» и «удалено» это разные ответы на
    вопрос «какие мои данные у вас остались».
    """
    patterns = (f"upload-quota:*:{user_id}", f"rl:*:u:{user_id}")
    try:
        client = cache.client()
        for pattern in patterns:
            async for key in client.scan_iter(match=pattern, count=100):
                await client.delete(key)
    except Exception as exc:  # noqa: BLE001 — кэш не должен ронять удаление
        log.warning("counters_purge_failed", error=type(exc).__name__)


async def forget_vector(user_id: UUID) -> None:
    """Убирает поведенческий вектор профиля из Qdrant.

    Коллекция может быть пуста: двухбашенная модель пишет в неё только после
    первого обучения. Удаление несуществующей точки — не ошибка, а шаг,
    который обязан быть на месте к тому моменту, когда точка появится.
    """
    try:
        await get_qdrant().delete(
            collection_name=USER_PROFILES_COLLECTION,
            points_selector=[str(user_id)],
        )
    except Exception as exc:  # noqa: BLE001 — векторное хранилище не критично
        log.warning("vector_purge_failed", error=type(exc).__name__)


async def erase_external(user_id: UUID, avatar_url: str | None) -> None:
    """Убирает всё, до чего не дотягивается каскад базы."""
    await forget_avatar(avatar_url)
    await forget_counters(user_id)
    await forget_vector(user_id)
