"""Узел `inspect`: разбор того, что вернулось на самом деле.

Не «модель думает, что получилось», а что пришло: статус запуска, класс ошибки,
вердикт проверки. Это единственное основание, по которому `verify` вправе
объявить шаг выполненным, и единственный источник для цикла дебага.

Узел чистый: он ничего не запускает и ни к кому не ходит. Всё, что ему нужно,
уже лежит в трассе — её пишут `execute` и `delegate`.
"""

from dataclasses import dataclass
from typing import Any

from langgraph.runtime import Runtime

from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.state import LeoState, Observation, ObservationKind, PlanStep

# Чем был вызов по сути. Разбор по имени, а не по результату: результат у
# запуска и у чтения выглядит одинаково — текстом.
_KINDS: dict[str, ObservationKind] = {
    "run_block": "run",
    "run_all": "run",
    "check_exercise": "check",
    "write_code": "edit",
    "edit_cell_range": "edit",
    "append_cell": "edit",
    "delete_cell": "edit",
    "reset_block": "edit",
    "navigate": "move",
    "open_article": "move",
    "focus_block": "move",
}

MAX_DETAIL = 1200

# Имена ошибок, за которыми стоит не код, а среда: песочница не поднята, набор
# данных не подключён, квота занята, запрос не доехал. Список — тот же, что
# знает интерфейс: имена приходят из `lab/execution/base.py` и попадают сюда
# квитанцией, а расходиться этим двум спискам нельзя.
BLOCKED_BY_ENVIRONMENT: frozenset[str] = frozenset(
    {
        "SandboxUnavailable",
        "SandboxBusy",
        "DatasetUnavailable",
        "ServiceError",
    },
)


def blocked_by_environment(detail: str) -> bool:
    """Помешала ли среда, а не код.

    Различать обязательно. Чинить своё решение в ответ на неподнятую песочницу
    — это перебор правок, который ничего не изменит: следующий запуск упадёт
    так же. Хуже только выдумать результат вместо отказа.
    """
    return any(name in detail for name in BLOCKED_BY_ENVIRONMENT)


def active_id(plan: list[PlanStep]) -> int | None:
    """Номер текущего шага плана; `None` — плана нет или он весь пройден."""
    return next((step.id for step in plan if step.status == "active"), None)


def classify(tool: str) -> ObservationKind:
    """К какому роду относится вызов."""
    if tool in _KINDS:
        return _KINDS[tool]
    if tool.startswith(("get_", "list_", "read_", "search_")):
        return "read"
    return "other"


def moves(observations: list[Observation]) -> bool:
    """Закрывает ли то, что произошло, текущий шаг плана.

    Сорвавшееся — не закрывает: на этом шаге агент и будет разбираться, иначе
    план бодро дойдёт до конца мимо нерешённой задачи.

    Одна лишь правка — тоже не закрывает. Написанный код решением не считается
    (§13), и шаг, закрытый записью в редактор, — это шаг, закрытый обещанием.
    Практическое следствие важнее формального: цикл «поправил, запустил, упало»
    двигал бы план на каждой удавшейся правке, и оба предела — итерации дебага
    на шаг и «план не двигается» — не сработали бы никогда.
    """
    if not observations or not all(item.ok for item in observations):
        return False
    return any(item.kind != "edit" for item in observations)


def advance(plan: list[PlanStep], observations: list[Observation]) -> list[PlanStep]:
    """Двигает план: закрытый шаг уходит, следующий становится текущим."""
    if not plan or not moves(observations):
        return plan

    moved = [step.model_copy() for step in plan]
    active = next((step for step in moved if step.status == "active"), None)
    if active is None:
        return moved

    active.status = "done"
    following = next((step for step in moved if step.status == "pending"), None)
    if following is not None:
        following.status = "active"
    return moved


@dataclass(frozen=True, slots=True)
class Runs:
    """Сколько запусков было, сколько упало и сколько не состоялось вовсе."""

    total: int
    failed: int
    blocked: int


def count_runs(observations: list[Observation]) -> Runs:
    """Разбирает запуски по тому, что именно с ними случилось.

    Дебагом считается только упавший запуск, за которым стоит код. Отказ среды
    в этот счёт не идёт: бюджет попыток починить тратился бы на то, чего агент
    починить не может.
    """
    runs = [item for item in observations if item.kind == "run"]
    return Runs(
        total=len(runs),
        failed=sum(1 for item in runs if not item.ok and not item.blocked),
        blocked=sum(1 for item in runs if item.blocked),
    )


async def inspect(state: LeoState, runtime: Runtime[LeoContext]) -> dict[str, Any]:
    """Превращает свежие шаги трассы в наблюдения и считает по ним."""
    del runtime

    fresh_steps = state.trace[state.inspected :]
    if not fresh_steps:
        return {"inspected": len(state.trace)}

    observations = [
        Observation(
            tool=step.tool or "unknown",
            ok=not step.is_error,
            kind=classify(step.tool or ""),
            detail=step.label[:MAX_DETAIL],
            blocked=step.is_error and blocked_by_environment(step.label),
        )
        for step in fresh_steps
    ]

    runs = count_runs(observations)
    succeeded = all(item.ok for item in observations)

    # Отметка движения плана: по ней видно, что агент топчется. Сам по себе
    # номер хода об этом не говорит — шаг мог честно считаться минуту.
    moved = advance(state.plan, observations)
    progressed = active_id(moved) != active_id(state.plan)

    return {
        "observations": [*state.observations, *observations],
        "inspected": len(state.trace),
        "runs": state.runs + runs.total,
        # Дебаг считается по упавшим запускам, а не по любым неудачам: не
        # найденная статья — не повод считать, что агент чинит свой код.
        "debug_rounds": state.debug_rounds + runs.failed,
        # Счёт на шаг плана обнуляется движением плана, а не удачей отдельного
        # вызова. Иначе цикл «поправил — запустил — упало» сбрасывал бы его на
        # каждой удавшейся правке, и предел §7 не сработал бы никогда.
        "debug_on_step": 0 if progressed else state.debug_on_step + runs.failed,
        "failures_in_row": 0 if succeeded else state.failures_in_row + 1,
        "blocked_runs": state.blocked_runs + runs.blocked,
        "plan": moved,
        "plan_moved_at": state.steps if progressed else state.plan_moved_at,
    }
