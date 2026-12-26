"""Проверка, что StrEnum-колонки объявлены типом перечисления.

Такая колонка, объявленная обычной строкой, ведёт себя корректно ровно до
первого чтения из базы: объект, созданный в той же сессии, помнит член
перечисления, а прочитанный обратно возвращает `str` — и обращение к
`.value` падает уже в проде. Тест ловит это на любой новой модели.
"""

import enum

import pytest
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import configure_mappers

from app import models
from app.shared import enums as shared_enums


def _project_enums() -> set[type[enum.StrEnum]]:
    """Все перечисления проекта из общего модуля."""
    found: set[type[enum.StrEnum]] = set()
    for name in dir(shared_enums):
        candidate = getattr(shared_enums, name)
        if (
            isinstance(candidate, type)
            and issubclass(candidate, enum.StrEnum)
            and candidate.__module__ == shared_enums.__name__
        ):
            found.add(candidate)
    return found


def _enum_columns() -> list[tuple[str, str, str]]:
    """Пары «модель, колонка, тип» для полей, аннотированных перечислением."""
    configure_mappers()
    names = {cls.__name__: cls for cls in _project_enums()}
    rows: list[tuple[str, str, str]] = []
    for mapper in models.Base.registry.mappers:
        annotations = getattr(mapper.class_, "__annotations__", {})
        for column in mapper.local_table.columns:
            annotation = str(annotations.get(column.key, ""))
            if any(name in annotation for name in names):
                rows.append(
                    (mapper.class_.__name__, column.key, type(column.type).__name__),
                )
    return rows


def test_enum_columns_are_discovered() -> None:
    """Санити-проверка самого теста: перечисления в моделях есть."""
    assert len(_enum_columns()) > 10


@pytest.mark.parametrize(("model", "column", "kind"), _enum_columns())
def test_enum_column_uses_enum_type(model: str, column: str, kind: str) -> None:
    assert kind == SqlEnum.__name__, (
        f"{model}.{column} объявлена как {kind}: из базы вернётся str, "
        f"а не член перечисления"
    )
