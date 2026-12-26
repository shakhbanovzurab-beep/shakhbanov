"""Знания о данных: учебные наборы, их таблицы, связи и файлы хранилища.

Это knowledge layer для Leo и обзора данных читателю; форма повторяет
контракт `frontend/src/features/lab/types.ts`.
"""

from typing import Literal

from pydantic import BaseModel, Field

from app.features.lab.outputs import CellValue

DatasetKind = Literal["postgres", "s3"]


class ColumnSchema(BaseModel):
    """Колонка учебной таблицы вместе с ролью в предметной области."""

    name: str
    type: str
    nullable: bool = True
    # Зачем поле нужно: подсказка Leo и читателю.
    note: str | None = None
    primary_key: bool = False
    # Внешний ключ в виде `таблица.колонка`.
    references: str | None = None


class TableSchema(BaseModel):
    """Таблица учебного набора."""

    name: str
    # `schema` затеняет унаследованный от BaseModel атрибут, поэтому поле
    # названо иначе, а на провод уходит под именем из контракта.
    schema_name: str = Field(default="public", serialization_alias="schema")
    note: str = ""
    columns: list[ColumnSchema] = Field(default_factory=list)
    # Оценка числа строк: точный COUNT(*) на учебных данных не нужен.
    approx_rows: int = 0
    # Несколько настоящих строк-примеров: без них Leo и читатель гадают о
    # содержимом. Выдуманные примеры хуже отсутствующих.
    sample: list[dict[str, CellValue]] = Field(default_factory=list)


class RelationSchema(BaseModel):
    """Связь между таблицами — то, что нужно Leo, чтобы собрать JOIN."""

    # `from` — ключевое слово Python, поэтому имя поля отличается от
    # проводного. Псевдоним только на сериализацию: на проводе остаётся
    # ровно то, что объявлено в `types.ts`.
    from_table: str = Field(serialization_alias="from")
    to: str
    on: str
    kind: Literal["one-to-many", "many-to-one", "many-to-many"]


class StorageObject(BaseModel):
    """Файл в объектном хранилище: слой знаний PySpark."""

    path: str
    format: Literal["parquet", "csv", "json", "delta"]
    size_bytes: int
    note: str = ""
    columns: list[ColumnSchema] = Field(default_factory=list)
    partitioned_by: list[str] = Field(default_factory=list)


class DatasetSummary(BaseModel):
    """Карточка датасета в списке: без схемы, чтобы список шёл одним запросом."""

    id: str
    title: str
    kind: DatasetKind
    engine: str
    note: str
    # Курсы, в которых датасет используется: по ним фильтруется выбор.
    courses: list[str] = Field(default_factory=list)


class DatasetSchema(DatasetSummary):
    """Полное описание датасета — knowledge layer для Leo.

    Один тип и для PostgreSQL, и для S3: у первого заполнены `tables` и
    `relations`, у второго — `objects`. Так обзор данных и контекст Leo
    собираются одним кодом для обоих движков.
    """

    tables: list[TableSchema] = Field(default_factory=list)
    relations: list[RelationSchema] = Field(default_factory=list)
    objects: list[StorageObject] = Field(default_factory=list)
    # Особенности набора: чего в нём нет, где данные подчищены.
    caveats: list[str] = Field(default_factory=list)
