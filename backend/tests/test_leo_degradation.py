"""Лестница деградации: что делать, когда среда не отвечает.

§11 называет три ступени и итог: нет модели — честный отказ; нет исполнителя —
объяснение и работа без запуска; нет датасета — сказать прямо. «Выдумывать
результат вместо отказа — худший из возможных исходов.»

Всё держится на одном различении: упал код читателя или не сработала среда. Со
стороны они выглядят одинаково — запуск вернул ошибку, — но требуют
противоположного. Ошибку кода агент чинит. Отказ среды чинить нечем: следующий
запуск упадёт так же, а бюджет попыток уйдёт на то, что от агента не зависит.

Поэтому отказ среды не считается кругом дебага, не заставляет доказывать
непроверенное и после второго раза останавливает работу — с объяснением, а не
молчанием.
"""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.graph.limits import explain
from app.features.leo.graph.nodes.inspect import (
    blocked_by_environment,
    count_runs,
    inspect,
)
from app.features.leo.graph.nodes.verify import (
    BLOCKED,
    MAX_BLOCKED,
    just_blocked,
    unproven,
    verify,
)
from app.features.leo.graph.state import LeoState, Observation
from app.features.leo.models import Conversation
from app.features.leo.schemas import TraceStep
from app.shared.enums import Locale
from tests.leo_harness import context, conversation, runtime  # noqa: F401


def seen(tool: str, *, ok: bool = True, kind: str = "run", blocked: bool = False) -> Observation:
    """Разобранный результат вызова."""
    return Observation(tool=tool, ok=ok, kind=kind, blocked=blocked)  # type: ignore[arg-type]


def ran(label: str) -> TraceStep:
    """Шаг трассы об упавшем запуске."""
    return TraceStep(label=f"run_block: {label}", tool="run_block", is_error=True)


# --- Что считать отказом среды ---


@pytest.mark.parametrize(
    "label",
    [
        "статус error\nSandboxUnavailable: песочница не настроена на этом стенде",
        "статус error\nSandboxBusy: дождитесь предыдущей ячейки",
        "статус error\nDatasetUnavailable: набор подключается вместе с PostgreSQL",
        "статус error\nServiceError: связь с песочницей прервалась",
    ],
    ids=["песочницы нет", "квота занята", "набора данных нет", "не доехало"],
)
def test_the_environment_refusing_is_not_a_code_error(label: str) -> None:
    """Четыре разных отказа среды, и ни один не про код читателя."""
    assert blocked_by_environment(label) is True


@pytest.mark.parametrize(
    "label",
    [
        "статус error\nNameError: name 'df' is not defined",
        'статус error\nUndefinedColumn: column "titel" does not exist',
        "статус error\nZeroDivisionError: division by zero",
    ],
    ids=["нет имени", "нет колонки", "деление на ноль"],
)
def test_a_broken_query_is_not_the_environment(label: str) -> None:
    """А это — ровно то, что агент обязан чинить сам."""
    assert blocked_by_environment(label) is False


# --- Счёт запусков ---


def test_a_refused_run_is_not_a_debug_round() -> None:
    """Бюджет попыток починить не тратится на то, чего не починить.

    Иначе агент перебирал бы правки решения, пока не кончится предел, — и все
    они упали бы одинаково, потому что дело не в них.
    """
    runs = count_runs([seen("run_block", ok=False, blocked=True)])

    assert (runs.total, runs.failed, runs.blocked) == (1, 0, 1)


def test_a_broken_run_is_a_debug_round() -> None:
    """Упавший по своей вине запуск — это круг дебага, как и был."""
    runs = count_runs([seen("run_block", ok=False)])

    assert (runs.total, runs.failed, runs.blocked) == (1, 1, 0)


async def test_inspect_marks_the_environment_refusal(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
) -> None:
    """Разбор помечает отказ среды и не пишет его в дебаг."""
    state = LeoState(trace=[ran("статус error\nSandboxUnavailable: не настроена")])

    update = await inspect(state, runtime(context(session, conversation)))

    assert update["observations"][0].blocked is True
    assert update["debug_rounds"] == 0
    assert update["blocked_runs"] == 1
    # Запуск всё равно был: он стоил читателю попытки, и счёт запусков это
    # обязан отражать.
    assert update["runs"] == 1


async def test_inspect_counts_a_real_failure_as_before(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
) -> None:
    """Ошибка кода считается дебагом, как и считалась."""
    state = LeoState(trace=[ran("статус error\nNameError: name 'df' is not defined")])

    update = await inspect(state, runtime(context(session, conversation)))

    assert update["observations"][0].blocked is False
    assert update["debug_rounds"] == 1
    assert update["blocked_runs"] == 0


# --- Что делает узел проверки ---


def test_a_fresh_refusal_is_noticed() -> None:
    """Про отказ говорится один раз, а не на каждом заходе в узел.

    Наблюдение об отказе из состояния никуда не девается: сверяйся узел с ним,
    он повторял бы указание бесконечно, и ход крутился бы вокруг одного отказа
    до исчерпания бюджета — ровно так это и вело себя, пока не появилась
    отметка.
    """
    assert just_blocked(LeoState(blocked_runs=1)) is True
    assert just_blocked(LeoState(blocked_runs=1, blocked_told=1)) is False
    assert just_blocked(LeoState(blocked_runs=2, blocked_told=1)) is True
    assert just_blocked(LeoState()) is False


async def test_the_model_is_told_to_work_without_running(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
) -> None:
    """Отказ среды разворачивает агента к разбору словами, а не к починке."""
    state = LeoState(
        observations=[seen("run_block", ok=False, blocked=True)],
        blocked_runs=1,
        answering=True,
    )

    command = await verify(state, runtime(context(session, conversation)))

    assert command.goto == "reason"
    assert command.update is not None
    assert command.update["messages"][-1]["content"] == BLOCKED(Locale.RU)
    # Отметка сдвинулась: второй раз про тот же отказ не скажут.
    assert command.update["blocked_told"] == 1


async def test_a_second_refusal_stops_the_work(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
) -> None:
    """Ждать, что среда поднимется посреди хода, незачем."""
    state = LeoState(
        observations=[seen("run_block", ok=False, blocked=True)],
        blocked_runs=MAX_BLOCKED,
    )

    command = await verify(state, runtime(context(session, conversation)))

    assert command.goto == "respond"
    assert command.update == {"stop_reason": "environment"}


def test_the_stop_is_explained_in_words() -> None:
    """Причина доезжает до читателя словами, а не кодом."""
    assert explain("environment", Locale.RU) == "учебная среда сейчас не считает"


# --- Непроверенное называется непроверенным ---


def test_unproven_work_is_still_pushed_back() -> None:
    """Правка без запуска по-прежнему не проходит за решение (§13)."""
    state = LeoState(observations=[seen("write_code", kind="edit")])

    assert unproven(state) is True


def test_a_blocked_environment_does_not_demand_the_impossible() -> None:
    """Требовать запуска там, где запускать нечем, — путь в бесконечный круг.

    Правильный ответ в этом случае — назвать код непроверенным, и об этом
    модели говорит отдельное указание. Гонять же её за доказательством,
    которого среда не выдаст, значит потратить бюджет и не ответить вовсе.
    """
    state = LeoState(
        observations=[seen("write_code", kind="edit"), seen("run_block", ok=False, blocked=True)],
        blocked_runs=1,
    )

    assert unproven(state) is False
