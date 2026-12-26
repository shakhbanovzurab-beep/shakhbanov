"""Разделы, теги и серии материалов."""

from typing import TYPE_CHECKING

from sqlalchemy import Column, ForeignKey, Integer, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.features.posts.models import Post

post_tags = Table(
    "post_tags",
    Base.metadata,
    Column("post_id", ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True),
    # Индекс по тегу отдельно от первичного ключа. Ключ — пара
    # `(post_id, tag_id)`, и выборка по одному тегу им не обслуживается:
    # страница тега просматривала таблицу связей целиком, и она же считалась
    # внутри подбора похожих материалов на каждом просмотре статьи.
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True, index=True),
)


class Category(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Раздел блога: «СТАТИСТИКА», «ЛАБОРАТОРИЯ» и т.д."""

    __tablename__ = "categories"

    slug: Mapped[str] = mapped_column(String(140), unique=True, index=True)
    name_ru: Mapped[str] = mapped_column(String(120))
    name_en: Mapped[str] = mapped_column(String(120))
    description_ru: Mapped[str | None] = mapped_column(Text, default=None)
    description_en: Mapped[str | None] = mapped_column(Text, default=None)
    accent_color: Mapped[str | None] = mapped_column(String(16), default=None)
    position: Mapped[int] = mapped_column(Integer, default=0)

    posts: Mapped[list["Post"]] = relationship(back_populates="category")


class Tag(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Тег для перелинковки и кластеризации тем."""

    __tablename__ = "tags"

    slug: Mapped[str] = mapped_column(String(140), unique=True, index=True)
    name_ru: Mapped[str] = mapped_column(String(120))
    name_en: Mapped[str] = mapped_column(String(120))

    posts: Mapped[list["Post"]] = relationship(secondary=post_tags, back_populates="tags")


class Series(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Последовательность материалов: «Временные ряды с нуля»."""

    __tablename__ = "series"

    slug: Mapped[str] = mapped_column(String(140), unique=True, index=True)
    title_ru: Mapped[str] = mapped_column(String(200))
    title_en: Mapped[str] = mapped_column(String(200))
    description_ru: Mapped[str | None] = mapped_column(Text, default=None)
    description_en: Mapped[str | None] = mapped_column(Text, default=None)
    position: Mapped[int] = mapped_column(Integer, default=0)

    posts: Mapped[list["Post"]] = relationship(
        back_populates="series",
        order_by="Post.series_position",
    )


__all__ = ["Category", "Series", "Tag", "post_tags"]
