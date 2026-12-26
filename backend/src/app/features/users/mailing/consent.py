"""Согласие на информационные письма: дать, отозвать, проверить.

Согласие и тумблер «Дайджест на почту» — одно и то же решение читателя,
записанное в двух местах: в `users` лежит юридический факт (есть ли
действующее согласие и с какого момента), в `user_settings` — канал. Меняются
они только отсюда и только вместе, поэтому разойтись не могут: включённый
тумблер без согласия был бы рассылкой без основания, а согласие без тумблера —
отпиской, которую мы не исполнили.

Читатель — в одном из трёх состояний:

- согласие дано — `marketing_consent_at` заполнено, письма идут;
- согласие отозвано — `marketing_withdrawn_at` заполнено, писать нельзя;
- согласия не было — оба пусты, писать тоже нельзя.

Отсутствие согласия не превращается в отказ: читатель, не ставивший
галочку, ничего не отзывал, и в журнале у него нет ни одной строки.
"""

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import ColumnElement, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.features.users.mailing.models import ConsentEvent, ConsentSource
from app.features.users.models import User, UserSettings

log = get_logger(__name__)


class ConsentState(StrEnum):
    """Положение читателя относительно информационных писем."""

    GRANTED = "granted"
    WITHDRAWN = "withdrawn"
    NONE = "none"


def state_of(user: User) -> ConsentState:
    """В каком из трёх состояний читатель."""
    if user.marketing_consent_at is not None:
        return ConsentState.GRANTED
    if user.marketing_withdrawn_at is not None:
        return ConsentState.WITHDRAWN
    return ConsentState.NONE


def may_send(user: User, prefs: UserSettings | None) -> bool:
    """Можно ли сейчас отправить читателю информационное письмо."""
    return (
        user.is_active
        and user.email_verified_at is not None
        and user.marketing_consent_at is not None
        and prefs is not None
        and prefs.email_digest
    )


def may_send_clause() -> ColumnElement[bool]:
    """То же условие предикатом запроса — для отбора адресатов."""
    return and_(
        User.is_active.is_(True),
        User.email_verified_at.is_not(None),
        User.marketing_consent_at.is_not(None),
        UserSettings.email_digest.is_(True),
    )


def _settings_of(user: User) -> UserSettings:
    """Строка настроек читателя; заводится, если её не было."""
    if user.settings is None:
        user.settings = UserSettings()
    return user.settings


def grant(
    session: AsyncSession,
    user: User,
    source: ConsentSource,
    *,
    ip: str | None,
    now: datetime | None = None,
) -> None:
    """Фиксирует согласие. Коммит — за вызывающим.

    Повторное согласие при действующем не пишет строку в журнал и не
    сдвигает дату: юридически значим момент, когда оно было дано впервые
    после последнего отзыва, а не каждое нажатие на включённый тумблер.
    """
    prefs = _settings_of(user)
    prefs.email_digest = True
    if user.marketing_consent_at is not None:
        return
    moment = now or datetime.now(UTC)
    user.marketing_consent_at = moment
    user.marketing_withdrawn_at = None
    user.consent_ip = ip
    session.add(ConsentEvent(user=user, granted=True, source=source, ip=ip))
    log.info("mailing_consent_granted", user_id=str(user.id), source=source.value)


def withdraw(
    session: AsyncSession,
    user: User,
    source: ConsentSource,
    *,
    ip: str | None,
    now: datetime | None = None,
) -> None:
    """Фиксирует отзыв согласия. Коммит — за вызывающим.

    Отзыв без действующего согласия журнал не трогает: читатель, который
    никогда не соглашался, ничего не отзывал, и «отказ» в его истории был
    бы неправдой. Тумблер гасится в любом случае.
    """
    _settings_of(user).email_digest = False
    if user.marketing_consent_at is None:
        return
    user.marketing_consent_at = None
    user.marketing_withdrawn_at = now or datetime.now(UTC)
    session.add(ConsentEvent(user=user, granted=False, source=source, ip=ip))
    log.info("mailing_consent_withdrawn", user_id=str(user.id), source=source.value)


def apply_choice(
    session: AsyncSession,
    user: User,
    wanted: bool,
    source: ConsentSource,
    *,
    ip: str | None,
    now: datetime | None = None,
) -> None:
    """Галочка или тумблер: согласие дано или отозвано."""
    if wanted:
        grant(session, user, source, ip=ip, now=now)
    else:
        withdraw(session, user, source, ip=ip, now=now)
