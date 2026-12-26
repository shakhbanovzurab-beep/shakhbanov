"""Контракт учебной среды: форма ответов."""

import pytest
from httpx import AsyncClient

from app.features.lab.execution.base import UNAVAILABLE_ENAME, UnavailableLabRunner
from app.features.lab.schemas import ExecuteRequest
from tests.lab_contract.contract_fakes import API, RUN_PATHS, _keys


@pytest.mark.parametrize("language", ["python", "sql", "pyspark"])
async def test_execute_returns_execution_result(client: AsyncClient, language: str) -> None:
    response = await client.post(
        f"{API}{RUN_PATHS[language]}",
        json={"language": language, "code": "print(1)"},
    )

    body = response.json()
    assert response.status_code == 200
    assert set(body) == {"status", "outputs", "elapsed_ms", "execution_count"}
    assert body["status"] in {"success", "error", "timeout", "cancelled"}


async def test_unavailable_sandbox_names_the_reason(client: AsyncClient) -> None:
    """Читателю нужна причина, а не «ошибка выполнения».

    Статуса `unavailable` в контракте нет, и добавлять его ради временного
    состояния стенда значило бы менять `types.ts`. Отказ приезжает обычной
    ошибкой с говорящим именем — так же, как мок отвечает на неподключённый
    набор данных.
    """
    response = await client.post(
        f"{API}/execute/python",
        json={"language": "python", "code": "print('привет')"},
    )

    body = response.json()
    assert body["status"] == "error"
    assert body["outputs"][0]["ename"] == UNAVAILABLE_ENAME
    assert "песочница" in body["outputs"][0]["evalue"].lower()


async def test_sandbox_refuses_to_run_in_the_api_process() -> None:
    """Исполнение присланного кода в процессе API недопустимо."""
    result = await UnavailableLabRunner().run(
        ExecuteRequest(language="python", code="raise SystemExit(1)"),
        "a:проверка",
    )

    assert result.status == "error"
    assert [output.type for output in result.outputs] == ["error"]


async def test_check_returns_verdict_shape(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/exercises/check",
        json={"exercise_id": "sql-actors", "language": "sql", "code": "SELECT 1"},
    )

    body = response.json()
    assert response.status_code == 200
    assert set(body) == {"verdict", "score", "checks", "message", "hint"}
    assert body["verdict"] in {"correct", "partial", "incorrect"}
    assert 0 <= body["score"] <= 1


async def test_check_does_not_leak_the_reference_solution(client: AsyncClient) -> None:
    """Эталон и правила проверки наружу не отдаются ни одним эндпоинтом."""
    response = await client.post(
        f"{API}/exercises/check",
        json={"exercise_id": "sql-actors", "language": "sql", "code": "SELECT 1"},
    )

    assert _keys(response.json()) <= {
        "verdict",
        "score",
        "checks",
        "message",
        "hint",
        "id",
        "label",
        "passed",
        "detail",
    }


async def test_leo_ask_answers_with_blocks(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/leo/ask",
        json={
            "question": "Почему запрос не работает?",
            "context": {"language": "sql", "code": "SELECT 1"},
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert set(body) == {"id", "blocks", "suggestions"}
    assert body["blocks"][0]["type"] == "text"
