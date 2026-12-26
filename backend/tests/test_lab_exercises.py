"""Задания и проверка решений.

Три вещи, которых до этого не было ни одной. Задания живут в базе, а не в
моке фронтенда, откуда они уезжали в браузер вместе с эталонными решениями.
Проверка сверяет данные, а не вид кода. И эталон наружу не уходит — не
«отфильтрован», а отсутствует в схеме ответа.
"""

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.lab.dataset_schemas import DatasetSummary
from app.features.lab.execution.base import LabRunner
from app.features.lab.grading import (
    code_checks,
    rule_passed,
    same_answer,
    verdict_of,
    without_comments,
    without_literals,
)
from app.features.lab.models import Exercise
from app.features.lab.outputs import StreamOutput, TableColumn, TableOutput
from app.features.lab.schemas import (
    CheckItem,
    CheckRequest,
    CheckRule,
    ExecuteRequest,
    ExecutionResult,
)
from app.features.lab.service import CHECK_UNAVAILABLE, NOT_CONFIGURED, LabService

API = "/api/v1/lab"


def table(rows: list[list[Any]], columns: tuple[str, ...] = ("name", "n")) -> ExecutionResult:
    """Успешный запуск с табличным выводом."""
    return ExecutionResult(
        status="success",
        outputs=[
            TableOutput(
                columns=[TableColumn(name=name) for name in columns],
                rows=rows,
                total_rows=len(rows),
            ),
        ],
    )


def printed(text: str) -> ExecutionResult:
    """Успешный запуск с печатью."""
    return ExecutionResult(status="success", outputs=[StreamOutput(name="stdout", text=text)])


class ScriptedRunner(LabRunner):
    """Исполнитель, отвечающий по коду заранее заданным результатом."""

    def __init__(self, answers: dict[str, ExecutionResult], fallback: ExecutionResult) -> None:
        self._answers = answers
        self._fallback = fallback
        self.ran: list[str] = []

    async def run(self, request: ExecuteRequest, owner: str) -> ExecutionResult:
        """Отдаёт заготовленный результат для этого кода."""
        del owner
        self.ran.append(request.code)
        return self._answers.get(request.code.strip(), self._fallback)

    async def describe(self, summary: DatasetSummary) -> None:
        """Схему набора тест не спрашивает."""
        del summary


@pytest.fixture
async def exercise(session: AsyncSession) -> Exercise:
    """Задание с эталоном и одним требованием к коду."""
    row = Exercise(
        slug="sql-demo",
        language="sql",
        title="Демо",
        statement="Посчитайте строки.",
        requirements=["Сгруппируйте по имени."],
        starter_code="SELECT 1",
        dataset_id="dvdrental",
        hints=["Подсказка"],
        course="sql-basics",
        solution="SELECT name, COUNT(*) FROM t GROUP BY name",
        order_matters=True,
        rules=[
            {
                "id": "group",
                "label": "Группировка",
                "detail": "Нет GROUP BY.",
                "mentions": ["group by"],
                "contains": [],
            },
        ],
        hint="Смотрите в сторону GROUP BY.",
    )
    session.add(row)
    await session.commit()
    return row


def service_for(session: AsyncSession, runner: ScriptedRunner) -> LabService:
    """Сервис на поддельном исполнителе и настоящей базе."""
    return LabService(
        runners={"sql": runner, "python": runner, "pyspark": runner},
        db=session,
    )


# --- Разбор кода ---------------------------------------------------------


def test_comments_are_not_code() -> None:
    assert without_comments("SELECT 1 -- GROUP BY name").strip() == "SELECT 1"
    assert without_comments("x = 1  # round(y)").strip() == "x = 1"


def test_literals_keep_their_quotes_but_lose_content() -> None:
    assert without_literals("WHERE c = 'country'") == "WHERE c = ''"


def test_mentions_ignores_string_literals() -> None:
    """`WHERE country = 'Brazil'` не должно засчитывать слово из кавычек."""
    rule = CheckRule(id="c", label="Страна", detail="нет", mentions=["country"])

    assert rule_passed(rule, "WHERE co.country = 'Brazil'") is True
    assert rule_passed(rule, "WHERE x = 'country'") is False


def test_contains_finds_words_inside_strings() -> None:
    """У PySpark имена колонок живут в кавычках, и это единственное место."""
    rule = CheckRule(id="g", label="Группировка", detail="нет", contains=["payment_type"])

    assert rule_passed(rule, 'df.groupBy("payment_type")') is True


def test_alternatives_are_equal_options() -> None:
    rule = CheckRule(id="avg", label="Среднее", detail="нет", contains=["avg|mean", "fare"])

    assert rule_passed(rule, 'F.avg("fare")') is True
    assert rule_passed(rule, 'F.mean("fare")') is True
    assert rule_passed(rule, 'F.sum("fare")') is False


def test_commented_out_code_does_not_count() -> None:
    rule = CheckRule(id="g", label="Группировка", detail="нет", mentions=["group by"])

    assert rule_passed(rule, "SELECT 1 -- GROUP BY name") is False


def test_code_checks_explain_what_is_missing() -> None:
    rules = [CheckRule(id="g", label="Группировка", detail="Нет GROUP BY.", mentions=["group by"])]

    checks = code_checks(rules, "SELECT 1")

    assert checks[0].passed is False
    assert checks[0].detail == "Нет GROUP BY."


# --- Сверка результата ---------------------------------------------------


def test_answer_matches_regardless_of_column_names() -> None:
    """Верное решение вправе назвать колонки по-своему."""
    mine = table([["a", 2]], columns=("actor", "rentals"))
    reference = table([["a", 2]], columns=("name", "n"))

    assert same_answer(mine, reference, ordered=True) is True


def test_order_matters_when_the_task_says_so() -> None:
    mine = table([["b", 1], ["a", 2]])
    reference = table([["a", 2], ["b", 1]])

    assert same_answer(mine, reference, ordered=True) is False
    assert same_answer(mine, reference, ordered=False) is True


def test_printed_output_is_compared_when_there_is_no_table() -> None:
    assert same_answer(printed("Средний чек: 10\n"), printed("Средний чек: 10"), ordered=True)
    assert not same_answer(printed("Средний чек: 10"), printed("Средний чек: 11"), ordered=True)


def test_verdict_is_correct_only_when_everything_passed() -> None:
    passed = [CheckItem(id="a", label="A", passed=True)]

    verdict = verdict_of(passed, "подсказка")

    assert verdict.verdict == "correct"
    assert verdict.score == 1.0
    # Подсказка зачтённому решению не нужна.
    assert verdict.hint is None


def test_verdict_is_partial_when_some_passed() -> None:
    verdict = verdict_of(
        [
            CheckItem(id="a", label="A", passed=True),
            CheckItem(id="b", label="B", passed=False, detail="нет"),
        ],
        "подсказка",
    )

    assert verdict.verdict == "partial"
    assert verdict.score == 0.5
    assert verdict.hint == "подсказка"


# --- Проверка решения целиком --------------------------------------------


async def test_correct_solution_is_accepted(session: AsyncSession, exercise: Exercise) -> None:
    runner = ScriptedRunner({}, table([["a", 2]]))
    service = service_for(session, runner)

    verdict = await service.check(
        CheckRequest(
            exercise_id=exercise.slug,
            language="sql",
            code="SELECT name, COUNT(*) FROM t GROUP BY name",
            result=table([["a", 2]]),
        ),
    )

    assert verdict.verdict == "correct"
    assert [check.id for check in verdict.checks] == ["result", "group"]


async def test_wrong_result_is_not_accepted(session: AsyncSession, exercise: Exercise) -> None:
    runner = ScriptedRunner({}, table([["a", 2]]))
    service = service_for(session, runner)

    verdict = await service.check(
        CheckRequest(
            exercise_id=exercise.slug,
            language="sql",
            code="SELECT name, COUNT(*) FROM t GROUP BY name",
            result=table([["a", 99]]),
        ),
    )

    assert verdict.verdict == "partial"
    assert verdict.checks[0].id == "result"
    assert verdict.checks[0].passed is False


async def test_right_answer_by_hand_still_fails_the_code_rule(
    session: AsyncSession,
    exercise: Exercise,
) -> None:
    """Подогнать вывод руками мало: задание просило сгруппировать."""
    runner = ScriptedRunner({}, table([["a", 2]]))
    service = service_for(session, runner)

    verdict = await service.check(
        CheckRequest(
            exercise_id=exercise.slug,
            language="sql",
            code="SELECT 'a' AS name, 2 AS n",
            result=table([["a", 2]]),
        ),
    )

    assert verdict.verdict == "partial"
    assert verdict.checks[1].passed is False


async def test_unknown_exercise_is_not_graded(session: AsyncSession) -> None:
    service = service_for(session, ScriptedRunner({}, table([])))

    verdict = await service.check(
        CheckRequest(exercise_id="нет-такого", language="sql", code="SELECT 1"),
    )

    assert verdict.message == NOT_CONFIGURED


async def test_broken_reference_does_not_blame_the_reader(
    session: AsyncSession,
    exercise: Exercise,
) -> None:
    """Упал эталон — читателю нельзя говорить «неверно»."""
    failed = ExecutionResult(status="error", outputs=[])
    service = service_for(session, ScriptedRunner({}, failed))

    verdict = await service.check(
        CheckRequest(
            exercise_id=exercise.slug,
            language="sql",
            code="SELECT name, COUNT(*) FROM t GROUP BY name",
            result=table([["a", 2]]),
        ),
    )

    assert verdict.message == CHECK_UNAVAILABLE
    assert verdict.checks == []


async def test_solution_runs_without_the_readers_session(
    session: AsyncSession,
    exercise: Exercise,
) -> None:
    """Эталон считается начисто: переменными читателя его проверять нельзя."""
    runner = ScriptedRunner({}, table([["a", 2]]))
    service = service_for(session, runner)

    await service.check(
        CheckRequest(
            exercise_id=exercise.slug,
            language="sql",
            code="SELECT name, COUNT(*) FROM t GROUP BY name",
            result=table([["a", 2]]),
        ),
    )

    assert runner.ran == [exercise.solution]


# --- Наружу эталон не уходит ---------------------------------------------


async def test_exercise_endpoint_returns_only_public_fields(
    client: AsyncClient,
    exercise: Exercise,
) -> None:
    response = await client.get(f"{API}/exercises/{exercise.slug}")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "id",
        "language",
        "title",
        "statement",
        "requirements",
        "starter_code",
        "dataset_id",
        "hints",
        "timeout_ms",
        "course",
        "article_slug",
    }
    assert body["id"] == exercise.slug


async def test_no_endpoint_leaks_the_reference_solution(
    client: AsyncClient,
    exercise: Exercise,
) -> None:
    """Эталон и правила не должны встречаться ни в одном ответе."""
    definition = await client.get(f"{API}/exercises/{exercise.slug}")
    verdict = await client.post(
        f"{API}/exercises/check",
        json={"exercise_id": exercise.slug, "language": "sql", "code": "SELECT 1"},
    )

    for response in (definition, verdict):
        assert "GROUP BY name" not in response.text
        assert "order_matters" not in response.text
        assert "mentions" not in response.text


async def test_missing_exercise_answers_404(client: AsyncClient) -> None:
    response = await client.get(f"{API}/exercises/нет-такого")

    assert response.status_code == 404
