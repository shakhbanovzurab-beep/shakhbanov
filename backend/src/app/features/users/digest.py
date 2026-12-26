"""Еженедельный дайджест: кому, когда и о чём.

Тумблер «Дайджест на почту» стоял в кабинете с самого начала и не делал
ничего: задачи, которая бы его читала, не существовало. Потом она появилась,
но слала письма по тумблеру, а не по согласию, — и тумблер был включён по
умолчанию у каждого аккаунта, заведённого мимо формы регистрации.

Теперь рассылка устроена тремя слоями пакета `mailing`:

- **кому** — `consent`: только читателю с действующим согласием на
  информационные письма; согласие и тумблер меняются вместе и с записью в
  журнал;
- **когда** — `schedule` и `planner`: час читателя в его поясе, с переходами
  часов и догоняющим окном; выпуск заводится строкой очереди, одной на
  неделю;
- **как** — `sender`: захват, повторная проверка согласия, письмо, итог в
  журнале доставок; не больше одного письма на выпуск.

Пустой дайджест не отправляется вовсе. Письмо «за неделю ничего не вышло» —
это письмо, ради которого читатель нажмёт «спам», а следом перестанут доходить
письма входа и подтверждения адреса.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.security import TokenType, decode_token
from app.features.users.mailing import consent
from app.features.users.mailing.content import unsubscribe_url
from app.features.users.mailing.models import ConsentSource
from app.features.users.mailing.planner import plan
from app.features.users.mailing.sender import Report, drain
from app.features.users.models import User

__all__ = ["run", "unsubscribe", "unsubscribe_url"]

log = get_logger(__name__)


async def run(session: AsyncSession, now: datetime | None = None) -> Report:
    """Заводит выпуски тем, у кого наступил их час, и отправляет очередь."""
    moment = now or datetime.now(UTC)
    planned = await plan(session, moment)
    report = await drain(session, moment)
    if planned:
        log.info("digest_planned", deliveries=planned)
    return report


async def unsubscribe(session: AsyncSession, token: str, *, ip: str | None = None) -> None:
    """Отзывает согласие на письма по ссылке из письма.

    Отписка не требует входа намеренно: ссылка подписана, действует на один
    аккаунт и гасит ровно одно согласие. Требовать вход здесь значило бы
    сделать «отписаться» длиннее, чем «пожаловаться на спам».
    """
    payload = decode_token(token, TokenType.UNSUBSCRIBE)
    user = await session.get(User, UUID(payload["sub"]))
    if user is None:
        # Аккаунт удалён: писать уже некому, и «ссылка недействительна» в
        # ответ на просьбу больше не писать прозвучала бы как отказ.
        return
    consent.withdraw(session, user, ConsentSource.UNSUBSCRIBE_LINK, ip=ip)
    await session.commit()
    log.info("digest_unsubscribed", user_id=payload["sub"])
