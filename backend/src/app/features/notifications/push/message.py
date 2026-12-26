"""Что видит читатель на экране: заголовок, строка текста и адрес перехода.

Сообщение собирается на языке читателя и только из того, что и так видно на
сайте: имени из обсуждения, названия статьи, выдержки из публичной реплики.
Push показывается на экране блокировки, где его прочтёт любой, кто
взглянул на телефон, — поэтому о событиях аккаунта сообщается только сам
факт, без подробностей: что именно изменилось, читатель увидит в кабинете,
войдя в него.
"""

import json
from dataclasses import dataclass
from typing import Final, Literal
from uuid import UUID

from app.features.notifications.excerpt import excerpt_of
from app.features.notifications.models import Notification
from app.shared.enums import Locale, NotificationKind
from app.shared.paths import article_path

type Urgency = Literal["very-low", "low", "normal", "high"]

# Длина строки текста. Системы обрезают её сами, но по-разному: Android
# показывает две строки, macOS — одну, и обрезка посреди слова выглядит
# поломкой.
BODY_CHARS: Final = 140
# Сколько служба доставки держит сообщение для выключенного устройства.
# Ответ, пришедший через двое суток, — уже не новость: он лежит в
# колокольчике, а экран блокировки показывал бы его как свежий.
_TTL_SECONDS: Final[dict[NotificationKind, int]] = {
    NotificationKind.COMMENT_LIKE: 6 * 3600,
    NotificationKind.POST_REACTION: 6 * 3600,
    NotificationKind.NEW_POST: 24 * 3600,
}
_DEFAULT_TTL: Final = 48 * 3600
# Срочность определяет, разбудит ли служба телефон в режиме экономии.
# Оценки и новые статьи могут подождать; ответ и событие безопасности — нет.
_URGENCY: Final[dict[NotificationKind, Urgency]] = {
    NotificationKind.COMMENT_LIKE: "low",
    NotificationKind.POST_REACTION: "low",
    NotificationKind.NEW_POST: "low",
    NotificationKind.NEW_POST_IN_SERIES: "low",
    NotificationKind.LEO_DIGEST: "very-low",
}

# Заголовок сообщения по виду уведомления — ключ в словаре `_TEXT`.
_HEADLINE: Final[dict[NotificationKind, str]] = {
    NotificationKind.COMMENT_REPLY: "reply",
    NotificationKind.COMMENT_LIKE: "like",
    NotificationKind.POST_REACTION: "reaction",
    NotificationKind.NEW_POST: "new_post",
    NotificationKind.NEW_POST_IN_SERIES: "series",
    NotificationKind.LEO_DIGEST: "digest",
    NotificationKind.ACCOUNT: "account",
}

_ACCOUNT_URL: Final = "/account?tab=security"
_INBOX_URL: Final = "/account?tab=notifications"

_TEXT: Final[dict[Locale, dict[str, str]]] = {
    Locale.RU: {
        "reply": "{actor} ответил на ваш комментарий",
        "like": "Вашу реплику оценили",
        "reaction": "{actor} отреагировал на ваш материал",
        "new_post": "Новая статья",
        "series": "Новый материал в серии",
        "digest": "Дайджест готов",
        "account": "Изменение в аккаунте",
        "account_body": "Подробности — в кабинете, в разделе «Безопасность».",
        "someone": "Кто-то",
        "test": "Push работает",
        "test_body": "Так будут выглядеть уведомления на этом устройстве.",
    },
    Locale.EN: {
        "reply": "{actor} replied to your comment",
        "like": "Your comment got a like",
        "reaction": "{actor} reacted to your post",
        "new_post": "New post",
        "series": "A new post in the series",
        "digest": "Your digest is ready",
        "account": "Account update",
        "account_body": "See the details in your account, under Security.",
        "someone": "Someone",
        "test": "Push works",
        "test_body": "This is how notifications will look on this device.",
    },
}


@dataclass(frozen=True, slots=True)
class PushMessage:
    """Готовое к шифрованию сообщение и параметры его доставки."""

    title: str
    body: str
    url: str
    # Одинаковая метка заменяет прежнее уведомление на экране, а не
    # добавляет второе: пятый голос за ту же реплику не множит строки.
    tag: str
    notification_id: UUID | None = None
    urgency: Urgency = "normal"
    ttl: int = _DEFAULT_TTL
    # Тема у службы доставки: ещё не доставленное сообщение с той же темой
    # заменяется новым, и выключенный на ночь телефон утром получит одно
    # сообщение о голосах, а не двадцать.
    topic: str | None = None

    def encode(self) -> bytes:
        """JSON для сервис-воркера. Ключи короткие: предел службы — 4 КБ."""
        payload = {
            "title": self.title,
            "body": self.body,
            "url": self.url,
            "tag": self.tag,
            "id": str(self.notification_id) if self.notification_id else None,
        }
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()


@dataclass(frozen=True, slots=True)
class Subject:
    """Чего касается уведомление: кто, о чём и где это на сайте."""

    actor: str | None
    post_title: str | None
    post_slug: str | None
    # Язык читателя — для слов сообщения.
    locale: Locale
    # Язык версии статьи — для адреса: слаг принадлежит версии.
    page_locale: Locale


def compose(row: Notification, subject: Subject) -> PushMessage:
    """Сообщение о записанном уведомлении на языке читателя."""
    words = _TEXT[subject.locale]
    raw = (row.payload or {}).get("excerpt")
    page = article_path(subject.page_locale, subject.post_slug) if subject.post_slug else _INBOX_URL
    title, body, url, tag = _layout(
        row,
        words,
        _Facts(
            actor=subject.actor or words["someone"],
            post=subject.post_title or "",
            excerpt=excerpt_of(raw, BODY_CHARS) if isinstance(raw, str) else "",
            page=page,
        ),
    )
    is_like = row.kind == NotificationKind.COMMENT_LIKE and row.comment_id is not None
    return PushMessage(
        title=title,
        body=excerpt_of(body, BODY_CHARS),
        url=url,
        tag=tag,
        notification_id=row.id,
        urgency=_URGENCY.get(row.kind, "normal"),
        ttl=_TTL_SECONDS.get(row.kind, _DEFAULT_TTL),
        topic=f"like-{row.comment_id.hex[:24]}" if is_like and row.comment_id else None,
    )


@dataclass(frozen=True, slots=True)
class _Facts:
    """Готовые подстановки: имя, название, выдержка и адрес статьи."""

    actor: str
    post: str
    excerpt: str
    page: str


def _layout(row: Notification, words: dict[str, str], facts: _Facts) -> tuple[str, str, str, str]:
    """Заголовок, текст, адрес и метка для каждого вида уведомления.

    По умолчанию сообщение ведёт на статью и называет её; ниже — только
    виды, которым нужно другое.
    """
    title = words[_HEADLINE[row.kind]]
    body, url, tag = facts.post, facts.page, f"n:{row.id}"
    match row.kind:
        case NotificationKind.COMMENT_REPLY:
            title = title.format(actor=facts.actor)
            body = facts.excerpt or facts.post
            url = _anchor(facts.page, row.comment_id)
        case NotificationKind.COMMENT_LIKE:
            body = f"{facts.actor} · {facts.post}" if facts.post else facts.actor
            url, tag = _anchor(facts.page, row.comment_id), f"like:{row.comment_id}"
        case NotificationKind.POST_REACTION:
            title = title.format(actor=facts.actor)
            body, tag = f"{facts.excerpt} {facts.post}".strip(), f"react:{row.post_id}"
        case NotificationKind.LEO_DIGEST:
            url = _INBOX_URL
        case NotificationKind.ACCOUNT:
            body, url = words["account_body"], _ACCOUNT_URL
        case _:
            pass
    return title, body, url, tag


def _anchor(page: str, comment_id: UUID | None) -> str:
    """Адрес реплики внутри страницы, если страница — статья."""
    if comment_id is None or page == _INBOX_URL:
        return page
    return f"{page}#comment-{comment_id}"


def probe_message(locale: Locale) -> PushMessage:
    """Проверочное сообщение: приходит только на то устройство, что попросило."""
    words = _TEXT[locale]
    return PushMessage(
        title=words["test"],
        body=words["test_body"],
        url=_INBOX_URL,
        tag="test",
        ttl=600,
    )
