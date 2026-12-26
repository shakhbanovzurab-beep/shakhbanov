"""Тормоза агента: когда пора остановиться и как это назвать.

Пределы стоят порознь, а не одним счётчиком шагов, потому что срабатывают от
разного и означают разное. «Кончился бюджет» ничего не говорит ни читателю, ни
тому, кто будет разбираться; «заклинил дебаг», «одна и та же попытка дважды» и
«задача не двигается» — говорят.

Достигнутый предел — это остановка с объяснением, а не молчаливое зацикливание
и не тихое продолжение. Поэтому каждая функция возвращает причину, а не `bool`:
причина уходит в состояние, в трассу и в ответ читателю.

Модуль намеренно без побочных действий: он только считает. Решение остановиться
принимает узел `verify`, а показать это читателю — `respond`.
"""

import hashlib
from itertools import pairwise
from typing import Final

from app.core.config import settings
from app.features.leo.graph.state import Attempt, LeoState
from app.features.leo.i18n import Phrase
from app.shared.enums import Locale

# Человеческие названия причин: они доезжают до читателя, а не только в лог, —
# и потому на его языке.
REASONS: Final[dict[str, Phrase]] = {
    "step_budget": Phrase("исчерпан запас ходов", "out of moves"),
    "run_budget": Phrase("исчерпан запас запусков кода", "out of code runs"),
    "debug_budget": Phrase("слишком много попыток починить", "too many attempts to fix"),
    "debug_on_step": Phrase(
        "слишком много попыток починить один шаг",
        "too many attempts to fix one step",
    ),
    "circling": Phrase(
        "хожу по кругу между теми же блоками",
        "going in circles between the same blocks",
    ),
    "plan_stalled": Phrase("план не двигается", "the plan is not moving"),
    "failure_streak": Phrase("несколько шагов подряд не удались", "several steps in a row failed"),
    # nosec: это название причины остановки, а не секрет; bandit срабатывает
    # на слово «token» в ключе.
    "token_budget": Phrase(  # nosec B105
        "исчерпан бюджет токенов на задачу",
        "out of the token budget for the task",
    ),
    "cost_budget": Phrase(
        "исчерпан бюджет стоимости на задачу", "out of the cost budget for the task"
    ),
    "time_budget": Phrase("задача идёт слишком долго", "the task is taking too long"),
    "repeat": Phrase(
        "то же действие с теми же аргументами повторяется",
        "the same action with the same arguments is repeating",
    ),
    "no_completion": Phrase("модель не собрала ход", "the model did not complete its move"),
    # Не сбой: читатель вправе остановить работу, и это законный исход.
    "cancelled": Phrase("читатель остановил работу", "the reader stopped the work"),
    "environment": Phrase("учебная среда сейчас не считает", "the lab is not computing right now"),
}


def signature(name: str, arguments: dict[str, object]) -> str:
    """Отпечаток вызова: имя вместе с аргументами.

    По нему ловится повтор. Сравнивать вызовы по имени мало: «прочитай блок b1»
    и «прочитай блок b2» — разные действия, а «запусти b1» дважды подряд —
    одно и то же, и второй раз оно даст тот же результат.
    """
    payload = repr(sorted((key, repr(value)) for key, value in arguments.items()))
    return f"{name}:{hashlib.blake2s(payload.encode(), digest_size=8).hexdigest()}"


def code_hash(code: str) -> str:
    """Отпечаток попытки. Пробелы по краям строк не делают попытку новой."""
    normalized = "\n".join(line.rstrip() for line in code.strip().splitlines())
    return hashlib.blake2s(normalized.encode(), digest_size=8).hexdigest()


def already_tried(state: LeoState, attempt: Attempt) -> bool:
    """Такую попытку уже делали и она не сработала.

    Повторять неудавшееся — не упорство, а зацикливание: тот же код даст тот же
    результат. Совпадение означает, что подход пора менять.
    """
    return any(
        past.code_hash == attempt.code_hash and past.block_id == attempt.block_id and not past.ok
        for past in state.attempts
    )


def repeated_call(state: LeoState, calls: list[str]) -> bool:
    """Тот же набор вызовов, что и на прошлом шаге."""
    return bool(calls) and calls == state.last_calls


# Сколько последних действий разбирать на круги и с какой длины считать
# хождением. Четыре — это A, B, A, B: короче не отличить от обычного перехода
# между блоками, а он в двуязычной задаче законен.
CIRCLE_WINDOW: Final[int] = 6
MIN_CIRCLE: Final[int] = 4

# Круг — это ровно два блока. Три и больше — уже обход, а не хождение взад-вперёд.
CIRCLE_BLOCKS: Final[int] = 2

# Действия, которые дают результат. Пока среди них есть удавшееся, движение
# между блоками — это работа, а не круги.
PROVING: Final[frozenset[str]] = frozenset({"run_block", "run_all", "check_exercise"})


def circling(state: LeoState) -> bool:
    """Агент ходит между двумя блоками и ничего этим не добивается.

    Переход между блоками сам по себе законен: §6 прямо называет задачу на два
    языка обычным делом — SQL готовит витрину, Python строит по ней график.
    Кругом это становится тогда, когда за всё хождение не случилось ни одного
    удавшегося запуска или проверки: тогда блоки меняются, а дело — нет.
    """
    recent = state.actions[state.circle_from :][-CIRCLE_WINDOW:]
    blocks = [item.block_id for item in recent if item.block_id is not None]
    if len(blocks) < MIN_CIRCLE or len(set(blocks)) != CIRCLE_BLOCKS:
        return False
    if any(item.ok and item.action in PROVING for item in recent):
        return False
    return all(first != second for first, second in pairwise(blocks))


def stalled(state: LeoState) -> bool:
    """План стоит на одном шаге дольше положенного.

    Считается по ходам, а не по времени: длинный запуск — это работа, а десять
    ходов вокруг одного шага плана — нет.
    """
    if not state.plan:
        return False
    return state.steps - state.plan_moved_at >= settings.leo_max_steps_without_progress


def exhausted(state: LeoState, elapsed: float) -> str | None:
    """Какой предел исчерпан; `None` — можно продолжать.

    Порядок проверок — от самого объяснимого к самому общему: читателю полезнее
    услышать «не получилось починить», чем «кончились шаги», хотя формально
    верно и то, и другое.
    """
    spent_tokens = state.prompt_tokens + state.completion_tokens
    checks: tuple[tuple[str, bool], ...] = (
        ("debug_on_step", state.debug_on_step >= settings.leo_max_debug_per_step),
        ("debug_budget", state.debug_rounds >= settings.leo_max_debug_rounds),
        ("circling", circling(state)),
        ("plan_stalled", stalled(state)),
        ("failure_streak", state.failures_in_row >= settings.leo_max_failures_in_row),
        ("run_budget", state.runs >= settings.leo_max_runs),
        ("step_budget", state.steps >= settings.leo_max_tool_iterations),
        ("token_budget", spent_tokens >= settings.leo_turn_token_budget),
        ("cost_budget", state.cost_usd >= settings.leo_turn_cost_usd),
        ("time_budget", elapsed >= settings.leo_turn_seconds),
    )
    return next((reason for reason, tripped in checks if tripped), None)


def explain(reason: str | None, locale: Locale) -> str:
    """Причина остановки словами читателя."""
    if reason is None:
        return ""
    phrase = REASONS.get(reason)
    return phrase(locale) if phrase is not None else reason
