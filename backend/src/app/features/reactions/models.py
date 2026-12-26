"""Эмодзи-реакции на материалы."""

from uuid import UUID

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Reaction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Одна реакция одного пользователя на материал.

    Реакций у читателя столько, сколько он захочет, но каждая своя: дважды
    поставить один и тот же смайл нельзя, и уникальность стоит на тройке
    «материал — читатель — эмодзи». Так же устроены реакции в мессенджерах,
    и так же их читает человек: счётчик под статьёй показывает, сколько людей
    выбрали именно этот смайл, а не сколько раз нажали.
    """

    __tablename__ = "reactions"
    __table_args__ = (
        UniqueConstraint("post_id", "user_id", "emoji", name="reaction_once_per_emoji"),
        Index("ix_reactions_post_emoji", "post_id", "emoji"),
    )

    post_id: Mapped[UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    emoji: Mapped[str] = mapped_column(String(16))
