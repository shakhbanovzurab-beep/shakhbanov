"""Диалоги агента Leo: сообщения, вызовы инструментов и стоимость."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.shared.enums import Locale


class Conversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Диалог читателя с Leo. Гость опознаётся по anonymous_id."""

    __tablename__ = "leo_conversations"
    __table_args__ = (Index("ix_leo_conv_user_updated", "user_id", "updated_at"),)

    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        default=None,
    )
    anonymous_id: Mapped[str | None] = mapped_column(String(64), default=None, index=True)
    title: Mapped[str | None] = mapped_column(String(300), default=None)
    locale: Mapped[Locale] = mapped_column(default=Locale.RU)
    context_post_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("posts.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )

    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    is_flagged: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )


class Message(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Реплика диалога. `role` — user / assistant / tool."""

    __tablename__ = "leo_messages"
    __table_args__ = (Index("ix_leo_messages_conv_created", "conversation_id", "created_at"),)

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("leo_conversations.id", ondelete="CASCADE"),
    )
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text, default="")

    # Структурные блоки ответа: код, формулы, таблицы, графики, цитаты.
    blocks: Mapped[list[dict[str, object]] | None] = mapped_column(JSONB, default=None)
    citations: Mapped[list[dict[str, object]] | None] = mapped_column(JSONB, default=None)

    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    model: Mapped[str | None] = mapped_column(String(80), default=None)
    finish_reason: Mapped[str | None] = mapped_column(String(32), default=None)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
    tool_calls: Mapped[list["ToolCall"]] = relationship(
        back_populates="message",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    actions: Mapped[list["AgentAction"]] = relationship(
        back_populates="message",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class ToolCall(UUIDPrimaryKeyMixin, Base):
    """Один шаг трассировки: имя инструмента, аргументы, длительность."""

    __tablename__ = "leo_tool_calls"

    message_id: Mapped[UUID] = mapped_column(
        ForeignKey("leo_messages.id", ondelete="CASCADE"),
        index=True,
    )
    created_at: Mapped[datetime]
    tool_name: Mapped[str] = mapped_column(String(64))
    arguments: Mapped[dict[str, object] | None] = mapped_column(JSONB, default=None)
    result_summary: Mapped[str | None] = mapped_column(Text, default=None)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    is_error: Mapped[bool] = mapped_column(Boolean, default=False)
    step_index: Mapped[int] = mapped_column(Integer, default=0)

    message: Mapped[Message] = relationship(back_populates="tool_calls")


class AgentAction(UUIDPrimaryKeyMixin, Base):
    """Что агент сделал в интерфейсе читателя.

    Журнал обязателен и персистентен: без него «агент что-то поменял в моём
    ноутбуке» — это слово читателя против слова разработчика. Здесь записано,
    что именно, в каком блоке, что было до и что стало, и чем кончился запуск.

    Код читателя лежит здесь — и только здесь. В журнал приложения он не
    попадает никогда: логи читают походя и хранят иначе, а это его данные,
    ровно как его реплики в диалоге.
    """

    __tablename__ = "leo_actions"
    __table_args__ = (Index("ix_leo_actions_conv_created", "conversation_id", "created_at"),)

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("leo_conversations.id", ondelete="CASCADE"),
    )
    # Реплика, в которой это случилось. Пусто у хода, который не дошёл до
    # ответа: команда выполнена, а сообщение ещё не сохранено.
    message_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("leo_messages.id", ondelete="CASCADE"),
        default=None,
        index=True,
    )
    created_at: Mapped[datetime]
    # Команда: write_code, run_block, check_exercise, install_packages…
    action: Mapped[str] = mapped_column(String(64))
    block_id: Mapped[str | None] = mapped_column(String(128), default=None)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    # Однострочный отчёт — то же, что читатель видел в панели.
    note: Mapped[str | None] = mapped_column(Text, default=None)
    # Что было до правки и что стало. Заполнено только у правок кода.
    before: Mapped[str | None] = mapped_column(Text, default=None)
    after: Mapped[str | None] = mapped_column(Text, default=None)
    step_index: Mapped[int] = mapped_column(Integer, default=0)

    message: Mapped["Message | None"] = relationship(back_populates="actions")


class SystemPrompt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Версионируемый системный промпт Leo, редактируется из админки.

    Промпт принадлежит языковой версии, как и всё, что говорит Leo: русский
    промпт, отданный английскому диалогу, учит модель отвечать по-русски.
    Активный промпт свой у каждой версии.
    """

    __tablename__ = "leo_system_prompts"

    version: Mapped[int] = mapped_column(Integer, unique=True)
    locale: Mapped[Locale] = mapped_column(default=Locale.RU, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    content: Mapped[str] = mapped_column(Text)
    updated_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )


class Feedback(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Жалоба или оценка ответа Leo."""

    __tablename__ = "leo_feedback"

    message_id: Mapped[UUID] = mapped_column(
        ForeignKey("leo_messages.id", ondelete="CASCADE"),
        index=True,
    )
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )
    rating: Mapped[int] = mapped_column(Integer, default=0)
    reason: Mapped[str | None] = mapped_column(Text, default=None)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
