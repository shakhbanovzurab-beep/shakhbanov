"""Комментарии, голоса и вложения с AI-скорингом для премодерации."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Float, ForeignKey, Index, Integer, SmallInteger, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.features.users.models import User
from app.shared.enums import Locale, ModerationStatus

if TYPE_CHECKING:
    from app.features.posts.models import Post


class Comment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Ветка обсуждения под материалом."""

    __tablename__ = "comments"
    __table_args__ = (
        Index("ix_comments_post_status_created", "post_id", "status", "created_at"),
        Index("ix_comments_moderation_queue", "status", "created_at"),
        # Очередь модерации: непроверенных комментариев единицы против всей
        # истории обсуждений, и растёт индекс вместе с очередью, а не с ней.
        Index(
            "ix_comments_pending",
            text("created_at DESC"),
            postgresql_where=text("status IN ('pending', 'spam')"),
        ),
        # Корни ветки под материалом — то, что запрашивает страница статьи.
        # Порядок столбцов повторяет сортировку выдачи, поэтому строки читаются
        # уже упорядоченными и сортировать нечего.
        Index(
            "ix_comments_post_roots",
            "post_id",
            "locale",
            text("ups DESC"),
            "created_at",
            postgresql_where=text("status = 'approved' AND parent_id IS NULL"),
        ),
    )

    post_id: Mapped[UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    # Обсуждение принадлежит языковой версии, а не материалу: русская реплика
    # под английской статьёй — тот же текст на чужом языке, что и подставленный
    # перевод. Ветка, её ответы и счётчик живут в одной версии.
    locale: Mapped[Locale] = mapped_column(default=Locale.RU)
    author_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )
    parent_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("comments.id", ondelete="CASCADE"),
        default=None,
        index=True,
    )
    guest_name: Mapped[str | None] = mapped_column(String(120), default=None)
    body_md: Mapped[str] = mapped_column(Text, default="")
    body_html: Mapped[str] = mapped_column(Text, default="")
    depth: Mapped[int] = mapped_column(SmallInteger, default=0)
    # Голоса «за» и «против» считаются порознь, а не одной суммой. Иначе
    # минус одного читателя стирал бы плюс другого, и по счётчику нельзя было
    # бы понять, комментарий никого не задел или задел всех поровну.
    ups: Mapped[int] = mapped_column(Integer, default=0)
    downs: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[ModerationStatus] = mapped_column(
        default=ModerationStatus.PENDING,
        index=True,
    )

    # --- Оценки модели, показываются модератору как подсказка Leo ---
    ai_spam_score: Mapped[float | None] = mapped_column(Float, default=None)
    ai_toxicity_score: Mapped[float | None] = mapped_column(Float, default=None)
    ai_verdict: Mapped[str | None] = mapped_column(String(500), default=None)

    moderated_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )
    moderated_at: Mapped[datetime | None] = mapped_column(default=None)

    post: Mapped["Post"] = relationship(back_populates="comments")
    author: Mapped[User | None] = relationship(foreign_keys=[author_id], lazy="joined")
    replies: Mapped[list["Comment"]] = relationship(
        back_populates="parent",
        cascade="all, delete-orphan",
    )
    parent: Mapped["Comment | None"] = relationship(
        back_populates="replies",
        remote_side="Comment.id",
    )
    attachments: Mapped[list["CommentAttachment"]] = relationship(
        back_populates="comment",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    @property
    def display_name(self) -> str:
        """Имя, которое видит читатель: аккаунт или гостевой ник."""
        if self.author is not None:
            return self.author.display_name
        return self.guest_name or "Гость"

    @property
    def is_visible(self) -> bool:
        """Комментарий прошёл премодерацию."""
        return self.status == ModerationStatus.APPROVED


class CommentVote(TimestampMixin, Base):
    """Голос «за» или «против» — по одному на пользователя и комментарий."""

    __tablename__ = "comment_votes"

    comment_id: Mapped[UUID] = mapped_column(
        ForeignKey("comments.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    value: Mapped[int] = mapped_column(SmallInteger, default=1)


class CommentAttachment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Файл, приложенный к комментарию; хранится в S3.

    `comment_id` необязателен по существу дела: файл загружается раньше, чем
    появляется комментарий, и до отправки формы он ничей. Прежде столбец был
    NOT NULL, а загрузчик искал свободные вложения предикатом
    `comment_id IS NULL` — то есть вся ветка вложений была недостижима, и
    таблица за всё время не получила ни одной строки.
    """

    __tablename__ = "comment_attachments"
    __table_args__ = (
        # Ничьи вложения: их ищет уборщик, чтобы удалить брошенные файлы.
        # Привязанных со временем становится подавляющее большинство.
        Index(
            "ix_comment_attachments_unclaimed",
            "created_at",
            postgresql_where=text("comment_id IS NULL"),
        ),
    )

    comment_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("comments.id", ondelete="CASCADE"),
        default=None,
        index=True,
    )
    file_name: Mapped[str] = mapped_column(String(255))
    file_size: Mapped[int] = mapped_column(Integer)
    content_type: Mapped[str] = mapped_column(String(120))
    storage_key: Mapped[str] = mapped_column(String(512))

    # Кто загрузил. Нужно и для квоты, и для того, чтобы чужой файл нельзя
    # было приложить к своему комментарию.
    uploaded_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )

    comment: Mapped[Comment | None] = relationship(back_populates="attachments")
