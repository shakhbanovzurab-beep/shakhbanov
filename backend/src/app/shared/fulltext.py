"""Словарь полнотекстового поиска PostgreSQL под язык материала.

Вынесено в общий слой, потому что тем же словарём пользуются три места: сам
поиск, фильтр списка материалов и выражение хранимого `tsvector` в модели.
Разъехавшись, они дают тихую поломку: запрос разбирается одним словарём, а
вектор собран другим, основы слов не совпадают — и поиск молчит, не сообщая
об ошибке.
"""

from typing import Final

from sqlalchemy import cast, literal
from sqlalchemy.dialects.postgresql import REGCONFIG
from sqlalchemy.sql.elements import ColumnElement

from app.shared.enums import Locale

_REGCONFIG: Final[dict[Locale, str]] = {Locale.RU: "russian", Locale.EN: "english"}


def search_config(locale: Locale) -> ColumnElement[str]:
    """Словарь как `regconfig`: без приведения функция поиска не находится."""
    return cast(literal(_REGCONFIG[locale]), REGCONFIG)
