"""Сроки хранения персональных данных — те, что обещает политика сайта.

Политика (`/legal/privacy`, раздел 11) и Положение оператора
(`docs/legal/polozhenie.md`, раздел 5) называют сроки. Пока их никто не
исполнял, они оставались обещанием: обращения, коды входа, закрытые сессии
и история чтения копились бессрочно, хотя ч. 7 ст. 5 152-ФЗ требует хранить
данные не дольше, чем этого требует цель.

Правила собраны таблицей, а не разбросаны по слайсам: сроки — одно
решение, и меняются они вместе с текстом политики, в одном изменении.
Аккаунт и всё, что к нему привязано каскадом, здесь не трогается — у него
свой срок, «до удаления», и своя дорога (`features/users/erasure.py`).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, delete, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.core.db import Base
from app.features.auth.models import LoginCode, RefreshToken
from app.features.events.models import BehaviorEvent
from app.features.feedback.models import FeedbackMessage
from app.features.leo.models import Conversation
from app.features.recsys.models import RecommendationLog

YEAR = timedelta(days=365)


@dataclass(frozen=True, slots=True)
class Rule:
    """Строка таблицы устарела, когда любая из отметок старше срока."""

    name: str
    table: type[Base]
    keep: timedelta
    stamps: tuple[InstrumentedAttribute[Any], ...]


RULES: Sequence[Rule] = (
    # Код живёт 15 минут; сутки — запас на разбор жалобы «код не пришёл».
    Rule("login_codes", LoginCode, timedelta(days=1), (LoginCode.expires_at,)),
    # Закрытая сессия хранит IP и браузер; после закрытия они нужны только
    # для разбора инцидента, и месяца на это хватает.
    Rule(
        "refresh_tokens",
        RefreshToken,
        timedelta(days=30),
        (RefreshToken.expires_at, RefreshToken.revoked_at),
    ),
    Rule("feedback_messages", FeedbackMessage, YEAR, (FeedbackMessage.created_at,)),
    Rule("behavior_events", BehaviorEvent, YEAR, (BehaviorEvent.occurred_at,)),
    Rule("recommendation_logs", RecommendationLog, YEAR, (RecommendationLog.created_at,)),
    # Диалог считается по последней работе с ним: переписка, к которой
    # возвращались вчера, не старая. Сообщения уходят каскадом.
    Rule("leo_conversations", Conversation, YEAR, (Conversation.updated_at,)),
)


async def purge(session: AsyncSession, now: datetime) -> dict[str, int]:
    """Удаляет всё, у чего вышел срок, и возвращает число строк по правилам.

    Одна транзакция на все правила: уборка, оборвавшаяся на середине,
    выглядела бы в журнале как выполненная.
    """
    removed: dict[str, int] = {}
    for rule in RULES:
        cutoff = now - rule.keep
        statement = delete(rule.table).where(or_(*(stamp < cutoff for stamp in rule.stamps)))
        result = cast("CursorResult[Any]", await session.execute(statement))
        removed[rule.name] = result.rowcount
    await session.commit()
    return removed
