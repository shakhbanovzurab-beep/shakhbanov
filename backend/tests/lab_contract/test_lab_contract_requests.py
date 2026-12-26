"""Контракт учебной среды: наборы данных и границы запроса."""

from httpx import AsyncClient

from app.features.lab import schemas
from app.features.lab.execution.base import TIMEOUTS
from app.features.lab.schemas import ExecuteRequest
from app.features.lab.service import LabService
from tests.lab_contract.contract_fakes import API, RecordingRunner, only

# Идентификаторы, по которым собраны задания витрины. Список продублирован
# намеренно: он обязан совпадать с
# `frontend/src/features/lab/api/mock/datasets/index.ts`, и молчаливое
# расхождение оставило бы задание с неоткрывающимся набором.
FRONTEND_DATASET_IDS = [
    "dvdrental",
    "pagila",
    "northwind",
    "adventureworks",
    "chinook",
    "employees",
    "online_retail",
    "online_retail_ii",
    "clickstream",
    "online_shoppers",
    "lab-lake",
]


async def test_dataset_ids_match_the_frontend(client: AsyncClient) -> None:
    response = await client.get(f"{API}/datasets")

    assert [item["id"] for item in response.json()] == FRONTEND_DATASET_IDS


async def test_dataset_summary_has_no_schema(client: AsyncClient) -> None:
    """Список грузится одним запросом — схемы в карточке нет."""
    response = await client.get(f"{API}/datasets")

    assert set(response.json()[0]) == {"id", "title", "kind", "engine", "note", "courses"}


async def test_datasets_are_filtered_by_course(client: AsyncClient) -> None:
    response = await client.get(f"{API}/datasets", params={"course": "pyspark"})

    assert [item["id"] for item in response.json()] == ["lab-lake"]


async def test_dataset_schema_has_contract_shape(client: AsyncClient) -> None:
    response = await client.get(f"{API}/datasets/dvdrental/schema")

    body = response.json()
    assert response.status_code == 200
    assert set(body) == {
        "id",
        "title",
        "kind",
        "engine",
        "note",
        "courses",
        "tables",
        "relations",
        "objects",
        "caveats",
    }


async def test_dataset_schema_explains_why_it_is_empty(client: AsyncClient) -> None:
    """Пустой состав честнее выдуманного: по выдумке Leo строит JOIN в никуда."""
    response = await client.get(f"{API}/datasets/lab-lake/schema")

    body = response.json()
    assert body["objects"] == []
    assert body["caveats"] != []


async def test_unknown_dataset_is_not_found(client: AsyncClient) -> None:
    response = await client.get(f"{API}/datasets/сомнительный/schema")

    assert response.status_code == 404


# --- Границы запроса ---


async def test_language_must_match_the_path(client: AsyncClient) -> None:
    """Тихо исполнить Python по адресу SQL значило бы спрятать ошибку клиента."""
    response = await client.post(
        f"{API}/execute/python",
        json={"language": "sql", "code": "SELECT 1"},
    )

    assert response.status_code == 400


async def test_empty_code_is_rejected(client: AsyncClient) -> None:
    response = await client.post(f"{API}/execute/sql", json={"language": "sql", "code": ""})

    assert response.status_code == 422


async def test_oversized_code_is_rejected(client: AsyncClient) -> None:
    """Потолок длины — первый из лимитов запуска и самый дешёвый."""
    response = await client.post(
        f"{API}/execute/python",
        json={"language": "python", "code": "x" * (schemas.MAX_CODE_CHARS + 1)},
    )

    assert response.status_code == 422


async def test_unknown_language_is_rejected(client: AsyncClient) -> None:
    response = await client.post(f"{API}/execute/sql", json={"language": "bash", "code": "ls"})

    assert response.status_code == 422


async def test_requested_timeout_is_capped_by_the_stand() -> None:
    """Бюджет присылает клиент, а платит за него стенд."""
    runner = RecordingRunner()

    await LabService(only(runner)).execute(
        ExecuteRequest(language="sql", code="SELECT 1", timeout_ms=60 * 60 * 1000),
    )

    assert runner.seen[0].timeout_ms == TIMEOUTS["sql"] * 1000


async def test_shorter_timeout_is_left_alone() -> None:
    runner = RecordingRunner()

    await LabService(only(runner)).execute(
        ExecuteRequest(language="python", code="print(1)", timeout_ms=1500),
    )

    assert runner.seen[0].timeout_ms == 1500


async def test_elapsed_time_is_measured_by_the_service() -> None:
    """Секундомер в шапке показывает то, сколько ждал читатель."""
    result = await LabService(only(RecordingRunner())).execute(
        ExecuteRequest(language="python", code="print(1)"),
    )

    assert result.elapsed_ms >= 0
