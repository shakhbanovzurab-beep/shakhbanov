"""Пагинация: смещением для админки и курсором для публичных лент."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import Query
from pydantic import BaseModel, Field
from sqlalchemy import (
    ColumnElement,
    Select,
    SQLColumnExpression,
    func,
    literal,
    select,
    tuple_,
)

MAX_PAGE_SIZE = 100

# Предел смещения.
#
# Смещение заставляет PostgreSQL пройти и отбросить все строки до него: на
# сотне тысяч материалов `?offset=99000` — это девяносто девять тысяч
# прочитанных строк ради двадцати отданных, и стоимость растёт с номером
# страницы. Живой читатель до таких страниц не доходит никогда; доходят
# сканеры, и каждый их запрос дороже предыдущего.
#
# За пределом — курсорная лента: она стоит одинаково на любой глубине.
MAX_OFFSET = 10_000

# Докуда считать общее число.
#
# `COUNT(*)` по отфильтрованному набору выполняется на каждый запрос страницы и
# читает набор целиком. Точное число при этом нужно ровно для одного: показать,
# сколько всего страниц. «Больше десяти тысяч» отвечает на этот вопрос не хуже
# точного значения и стоит фиксированно.
COUNT_CAP = 10_000


class PageParams(BaseModel):
    """Параметры постраничной выборки со смещением."""

    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 20
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0


class Page[ItemT](BaseModel):
    """Страница с общим числом элементов.

    `total` ограничен сверху `COUNT_CAP`: значение, равное потолку, означает
    «столько и, возможно, больше». Точное число элементов не нужно ни одному
    потребителю страницы, а его вычисление читает весь отфильтрованный набор.
    """

    items: list[ItemT]
    total: int
    limit: int
    offset: int

    @property
    def is_total_exact(self) -> bool:
        """Точное ли `total` — или упёрся в потолок подсчёта."""
        return self.total < COUNT_CAP

    @property
    def has_more(self) -> bool:
        """Есть ли ещё элементы за текущей страницей."""
        return self.offset + len(self.items) < self.total


def capped_count(query: Select[tuple[Any, ...]]) -> Select[tuple[int]]:
    """Запрос числа строк, читающий не больше `COUNT_CAP` из них.

    Обычный `SELECT count(*)` проходит весь отфильтрованный набор, сколько бы
    он ни был. Здесь набор сначала обрезается `LIMIT`, и подсчёт идёт уже по
    обрезанному: стоимость перестаёт зависеть от размера каталога.
    """
    bounded = query.limit(COUNT_CAP).subquery()
    return select(func.count()).select_from(bounded)


class CursorPage[ItemT](BaseModel):
    """Лента с курсором: стабильна при вставках в начало."""

    items: list[ItemT]
    next_cursor: str | None = None


class Cursor(BaseModel):
    """Позиция в ленте, отсортированной по времени и идентификатору."""

    created_at: datetime
    item_id: UUID

    def before(
        self,
        created_at: SQLColumnExpression[datetime],
        item_id: SQLColumnExpression[UUID],
    ) -> ColumnElement[bool]:
        """Предикат «строго раньше курсора».

        Сравниваются кортежи целиком, а не столбцы по очереди с `OR`.
        PostgreSQL умеет пройти по составному индексу `(created_at, id)` ровно
        одним поиском, если условие записано сравнением строк-кортежей;
        разложенное на `OR` то же условие превращается в два просмотра и
        объединение.
        """
        return tuple_(created_at, item_id) < tuple_(
            literal(self.created_at),
            literal(self.item_id),
        )

    def encode(self) -> str:
        """Кодирует курсор в непрозрачную для клиента строку."""
        return urlsafe_b64encode(self.model_dump_json().encode()).decode().rstrip("=")

    @classmethod
    def decode(cls, raw: str) -> "Cursor":
        """Восстанавливает курсор; при мусоре на входе поднимает ValidationError."""
        padded = raw + "=" * (-len(raw) % 4)
        return cls.model_validate_json(urlsafe_b64decode(padded.encode()))


CursorQuery = Annotated[str | None, Query(description="Курсор из поля next_cursor")]
LimitQuery = Annotated[int, Field(ge=1, le=MAX_PAGE_SIZE)]
