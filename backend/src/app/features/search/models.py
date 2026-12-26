"""Чанки материалов: источник истины для семантического поиска.

Текст чанков живёт в PostgreSQL, а не только в Qdrant. Переиндексация, смена
модели эмбеддингов и разбор инцидента требуют исходных кусков под рукой:
потеря векторного хранилища не должна означать потерю данных.
"""

from datetime import datetime
from uuid import UUID, uuid5

from sqlalchemy import ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.shared.enums import Locale

# Пространство имён для идентификаторов точек Qdrant. Постоянное: id точки
# обязан выводиться из материала и позиции чанка детерминированно, иначе
# повторная индексация плодит дубликаты вместо перезаписи.
CHUNK_NAMESPACE = UUID("6f1d2c4a-9b3e-4f7a-8c21-5d0e7a9b13c4")


def chunk_point_id(post_id: UUID, locale: Locale, position: int) -> str:
    """Идентификатор точки Qdrant для чанка."""
    return str(uuid5(CHUNK_NAMESPACE, f"{post_id}:{locale.value}:{position}"))


class PostChunk(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Кусок материала вместе с отпечатком содержимого."""

    __tablename__ = "post_chunks"
    __table_args__ = (
        UniqueConstraint("post_id", "locale", "position", name="post_chunk_position"),
        Index("ix_post_chunks_locale_hash", "locale", "content_hash"),
    )

    post_id: Mapped[UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    locale: Mapped[Locale] = mapped_column(index=True)
    position: Mapped[int] = mapped_column(Integer)

    # Путь заголовков: по нему цитата Leo указывает на раздел материала, а не
    # просто на материал целиком.
    heading_path: Mapped[str] = mapped_column(String(500), default="")
    text: Mapped[str] = mapped_column(Text)

    # Отпечаток содержимого. Правка одного абзаца не должна оплачивать
    # переиндексацию всей статьи: неизменившийся чанк узнаётся по хэшу.
    content_hash: Mapped[str] = mapped_column(String(64))

    # Каким эмбеддером посчитан вектор. Смена модели делает старые векторы
    # несравнимыми, и по этому полю видно, что именно надо пересчитать.
    embedding_model: Mapped[str | None] = mapped_column(String(200), default=None)
    embedded_at: Mapped[datetime | None] = mapped_column(default=None)

    def point_id(self) -> str:
        """Идентификатор точки Qdrant для этого чанка."""
        return chunk_point_id(self.post_id, self.locale, self.position)
