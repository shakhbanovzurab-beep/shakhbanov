"""Контракт учебной среды: регистр имён на проводе."""

from httpx import AsyncClient
from pydantic import BaseModel

from app.features.lab import dataset_schemas, outputs, schemas
from tests.lab_contract.contract_fakes import API, _keys


def _lab_models() -> list[type[BaseModel]]:
    """Все модели контракта среды — во всех модулях, где они объявлены."""
    return [
        value
        for module in (schemas, outputs, dataset_schemas)
        for value in vars(module).values()
        if isinstance(value, type)
        and issubclass(value, BaseModel)
        and value.__module__ == module.__name__
    ]


def _wire_names(model: type[BaseModel]) -> list[str]:
    """Имена полей в том виде, в каком они уходят на провод."""
    return [
        field.serialization_alias or field.alias or name
        for name, field in model.model_fields.items()
    ]


def test_wire_is_snake_case_everywhere() -> None:
    """Одна конвенция на весь провод, включая запросы.

    Запросы приходили в camelCase, ответы уходили в snake_case. Две
    конвенции сразу заставляют помнить, какая сторона какую сторону
    называет, — и рано или поздно поле уезжает не в ту.
    """
    offenders = {
        f"{model.__name__}.{name}"
        for model in _lab_models()
        for name in _wire_names(model)
        if name != name.lower()
    }

    assert offenders == set()


def test_contract_field_names_survive_python_restrictions() -> None:
    """`schema` и `from` уходят на провод под именами из контракта.

    Первое затеняет атрибут BaseModel, второе — ключевое слово Python.
    Псевдоним на сериализацию решает обе задачи, но работает только пока
    ответы отдаются `by_alias`; здесь это и проверяется.
    """
    table = dataset_schemas.TableSchema(name="film").model_dump(by_alias=True)
    relation = dataset_schemas.RelationSchema(
        from_table="rental",
        to="inventory",
        on="rental.inventory_id = inventory.inventory_id",
        kind="many-to-one",
    ).model_dump(by_alias=True)

    assert "schema" in table
    assert relation["from"] == "rental"
    assert relation["to"] == "inventory"


async def test_no_camel_case_in_live_answers(client: AsyncClient) -> None:
    """То же самое, но по фактическим ответам, а не по объявлениям."""
    answers = [
        (await client.post(f"{API}/execute/python", json={"language": "python", "code": "1"})),
        (await client.get(f"{API}/datasets")),
        (await client.get(f"{API}/datasets/dvdrental/schema")),
        (
            await client.post(
                f"{API}/exercises/check",
                json={"exercise_id": "sql-actors", "language": "sql", "code": "SELECT 1"},
            )
        ),
    ]

    keys = {key for answer in answers for key in _keys(answer.json())}
    assert {key for key in keys if key != key.lower()} == set()
