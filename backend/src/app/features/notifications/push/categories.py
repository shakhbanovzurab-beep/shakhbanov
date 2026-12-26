"""Какой вид уведомления к какой категории push относится."""

from typing import Final

from sqlalchemy.orm import InstrumentedAttribute

from app.features.users.models import UserSettings
from app.shared.enums import NotificationKind, PushCategory

# Чего здесь нет, то на устройство не уходит вовсе и остаётся только в
# колокольчике. Так сделано с решением модератора по комментарию: это ответ
# на действие самого читателя, а не событие, ради которого стоит будить
# телефон.
CATEGORY_OF: Final[dict[NotificationKind, PushCategory]] = {
    NotificationKind.COMMENT_REPLY: PushCategory.REPLIES,
    NotificationKind.COMMENT_LIKE: PushCategory.REACTIONS,
    NotificationKind.POST_REACTION: PushCategory.REACTIONS,
    NotificationKind.NEW_POST: PushCategory.POSTS,
    NotificationKind.NEW_POST_IN_SERIES: PushCategory.POSTS,
    NotificationKind.LEO_DIGEST: PushCategory.POSTS,
    NotificationKind.ACCOUNT: PushCategory.ACCOUNT,
}

_COLUMNS: Final[dict[PushCategory, InstrumentedAttribute[bool]]] = {
    PushCategory.REPLIES: UserSettings.push_replies,
    PushCategory.REACTIONS: UserSettings.push_reactions,
    PushCategory.POSTS: UserSettings.push_posts,
    PushCategory.ACCOUNT: UserSettings.push_account,
}


def pushable(kind: NotificationKind) -> bool:
    """Уходит ли этот вид уведомлений на устройство вообще."""
    return kind in CATEGORY_OF


def setting_of(kind: NotificationKind) -> InstrumentedAttribute[bool]:
    """Столбец настроек, который разрешает push этого вида."""
    return _COLUMNS[CATEGORY_OF[kind]]


def allows(settings: UserSettings | None, kind: NotificationKind) -> bool:
    """Хочет ли читатель push этого вида. Нет строки настроек — умолчание «да»."""
    if not pushable(kind):
        return False
    if settings is None:
        return True
    return bool(getattr(settings, setting_of(kind).key))
