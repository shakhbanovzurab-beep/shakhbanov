"""Основа сервиса машинного чтения сайта: канонический адрес, опубликованное и XML-документ."""

# Модуль только строит XML и никогда его не разбирает, поэтому класс атак,
# от которого защищает defusedxml (XXE, billion laughs), здесь недостижим.
from xml.etree.ElementTree import Element, tostring  # nosec B405

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.core.config import settings
from app.features.posts.models import Post
from app.shared.enums import Locale, PostStatus


def xml_document(root: Element) -> bytes:
    """Готовый XML-документ с объявлением кодировки."""
    body: bytes = tostring(root, encoding="utf-8")
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + body


class SeoServiceBase:
    """Сессия запроса и то, на чём стоят и карта сайта, и фиды."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _url(self, path: str, locale: Locale = Locale.RU) -> str:
        """Канонический адрес: русская версия живёт в корне, английская — под /en.

        Корень под префиксом — это `/en`, а не `/en/`: со слэшем Next.js
        отвечает редиректом, и карта сайта звала бы краулера на 308.
        """
        prefix = "/en" if locale == Locale.EN else ""
        # Корень — это origin без завершающего слэша: именно такой адрес
        # страница объявляет каноническим, и карта сайта обязана совпадать с
        # ним символ в символ, иначе проверка «URL из карты == canonical»
        # расходится на ровном месте.
        if path == "/":
            return f"{settings.site_url}{prefix}"
        return f"{settings.site_url}{prefix}{path}"

    @staticmethod
    def _is_live() -> tuple[ColumnElement[bool], ColumnElement[bool]]:
        """Условие «материал доступен читателю» для запросов карты сайта."""
        return (
            Post.status == PostStatus.PUBLISHED,
            Post.is_indexable.is_(True),
        )

    def _published(self) -> Select[tuple[Post]]:
        """Опубликованные и разрешённые к индексации материалы."""
        return (
            select(Post)
            .where(*self._is_live())
            .options(selectinload(Post.translations))
            # Идентификатор в сортировке — разрыв ничьей: без него материалы,
            # опубликованные одной и той же секундой, встают в произвольном
            # порядке, и фид переставляет их между запросами.
            .order_by(Post.published_at.desc(), Post.id.desc())
        )
