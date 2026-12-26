"""Всё, что нужно для сообщений пачки доставок, — тремя запросами на пачку.

Доставка о голосе за реплику знает только идентификаторы: кто, за что, где.
Имя и название статьи собираются здесь на всю пачку разом, а не запросом на
сообщение: рассылка о новой статье — это сотни доставок за проход.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.notifications.models import Notification
from app.features.notifications.push.message import Subject
from app.features.notifications.push.models import PushDelivery, PushSubscription
from app.features.posts.models import PostTranslation
from app.features.users.models import User, UserSettings
from app.shared.enums import Locale


@dataclass(slots=True)
class Item:
    """Одна доставка со всем, от чего зависит решение и текст."""

    delivery: PushDelivery
    subscription: PushSubscription
    notification: Notification
    user: User
    settings: UserSettings | None


type Titles = dict[UUID, dict[Locale, tuple[str, str]]]


async def load(session: AsyncSession, ids: list[UUID]) -> list[Item]:
    """Доставки пачки вместе с устройством, уведомлением и адресатом."""
    rows = await session.execute(
        select(PushDelivery, PushSubscription, Notification, User, UserSettings)
        .join(PushSubscription, PushSubscription.id == PushDelivery.subscription_id)
        .join(Notification, Notification.id == PushDelivery.notification_id)
        .join(User, User.id == Notification.user_id)
        .outerjoin(UserSettings, UserSettings.user_id == User.id)
        .where(PushDelivery.id.in_(ids))
        # Захват только что сдвинул счётчик попыток в базе; объект, уже
        # лежащий в сессии, помнил бы прежнее число.
        .execution_options(populate_existing=True),
    )
    return [Item(*row) for row in rows.tuples()]


async def subjects(session: AsyncSession, items: Iterable[Item]) -> dict[UUID, Subject]:
    """Подстановки для сообщений: имя действующего лица и статья на языке адресата."""
    batch = list(items)
    actor_ids = {i.notification.actor_id for i in batch if i.notification.actor_id}
    post_ids = {i.notification.post_id for i in batch if i.notification.post_id}
    names: dict[UUID, str] = {}
    if actor_ids:
        found = await session.execute(
            select(User.id, User.display_name).where(User.id.in_(actor_ids)),
        )
        names = dict(found.tuples().all())
    titles: Titles = {}
    if post_ids:
        found_titles = await session.execute(
            select(
                PostTranslation.post_id,
                PostTranslation.locale,
                PostTranslation.title,
                PostTranslation.slug,
            ).where(PostTranslation.post_id.in_(post_ids)),
        )
        for post_id, locale, title, slug in found_titles.tuples():
            titles.setdefault(post_id, {})[locale] = (title, slug)
    return {item.notification.id: _subject(item, names, titles) for item in batch}


def _subject(item: Item, names: dict[UUID, str], titles: Titles) -> Subject:
    """Подстановки одного сообщения.

    Статья берётся на языке адресата, а если версии на нём нет — на любом из
    существующих: ссылка на русскую статью лучше, чем никакой.
    """
    row = item.notification
    locale = item.user.locale
    versions = titles.get(row.post_id, {}) if row.post_id else {}
    chosen = versions.get(locale) or next(iter(versions.values()), None)
    version_locale = locale if locale in versions else next(iter(versions), locale)
    return Subject(
        actor=names.get(row.actor_id) if row.actor_id else None,
        post_title=chosen[0] if chosen else None,
        post_slug=chosen[1] if chosen else None,
        locale=locale,
        page_locale=version_locale,
    )
