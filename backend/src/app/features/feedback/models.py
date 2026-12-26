"""Обращение, оставленное читателем в форме «Есть вопрос»."""

from datetime import datetime

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.shared.enums import Locale


class FeedbackMessage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Вопрос читателя и обстоятельства, при которых он был оставлен.

    Обращение хранится, а не только пересылается письмом: письмо теряется в
    почте, а закон требует показать, когда и на каком тексте согласия читатель
    дал согласие на обработку своих данных. Отсюда `consented_at` и
    `policy_revision` — они и есть доказательство, а не украшение таблицы.

    IP и User-Agent — тоже персональные данные, и живут они не «на всякий
    случай»: по ним разбирается злоупотребление формой. Политика называет
    и их, и срок, после которого обращение уничтожается.
    """

    __tablename__ = "feedback_messages"

    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(320), index=True)
    body: Mapped[str] = mapped_column(Text)
    locale: Mapped[Locale] = mapped_column(default=Locale.RU)
    # Отметка согласия: момент, когда галочка была поставлена, и редакция
    # политики, которая в этот момент была опубликована.
    consented_at: Mapped[datetime]
    policy_revision: Mapped[str] = mapped_column(String(32))
    ip_address: Mapped[str | None] = mapped_column(String(64), default=None)
    user_agent: Mapped[str | None] = mapped_column(String(512), default=None)
