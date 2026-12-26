"""Проверка решения: сверка с эталоном и требования к коду.

Решение засчитывается по данным, а не по виду запроса. Один и тот же ответ
пишется десятком способов, и придираться к формулировке значит проверять
стиль вместо результата. Поэтому эталон исполняется тем же исполнителем, что
и код читателя, и сравниваются два результата.

Требования к коду идут вторым слоем и отвечают на другой вопрос: решил ли
читатель ту задачу, которую просили. «Выведите пять строк» можно выполнить,
вписав пять строк руками, — результат сойдётся, а задание останется
нерешённым. Правило про LIMIT это ловит.

Подогнать ответ под проверку нельзя ещё и потому, что эталон исполняется
здесь и сейчас: сравнивать не с чем, пока запрос не выполнен.
"""

from app.features.lab.outputs import TableOutput
from app.features.lab.schemas import CheckItem, CheckRule, CheckVerdict, ExecutionResult

# Сколько строк сверять. Учебный запрос легко возвращает миллионы; расхождение,
# если оно есть, видно на первой тысяче.
MAX_COMPARED_ROWS = 1000

MATCHED = "Результат совпал с эталоном."
MISMATCHED = "Результат не совпал с эталоном."
NOT_RUN = "Код не выполнялся — сначала запустите его."
FAILED = "Код завершился ошибкой, сверять нечего."
NO_REFERENCE = "Для этого задания проверка ещё не настроена."


def without_comments(code: str) -> str:
    """Убирает комментарии: закомментированный код за решение не считается."""
    lines = []
    for line in code.splitlines():
        cut = min(
            (position for position in (line.find("--"), line.find("#")) if position >= 0),
            default=-1,
        )
        lines.append(line if cut < 0 else line[:cut])
    return "\n".join(lines)


def without_literals(code: str) -> str:
    """Убирает содержимое строковых литералов, оставляя сами кавычки."""
    out: list[str] = []
    quote: str | None = None
    for char in code:
        if quote is None and char in {"'", '"'}:
            quote = char
            out.append(char)
        elif quote is not None and char == quote:
            quote = None
            out.append(char)
        elif quote is None:
            out.append(char)
    return "".join(out)


def _found(needle: str, haystack: str) -> bool:
    """Встретилось ли требуемое слово.

    Вертикальная черта задаёт равноправные варианты: `avg|mean` выполнено
    любым из них. Это всё, что нужно сверх конъюнкции, — правило остаётся
    описанием, а не программой.
    """
    return any(variant in haystack for variant in needle.lower().split("|") if variant)


def rule_passed(rule: CheckRule, code: str) -> bool:
    """Выполнено ли требование к коду."""
    bare = without_comments(code).lower()
    outside = without_literals(bare)
    return all(_found(word, outside) for word in rule.mentions) and all(
        _found(word, bare) for word in rule.contains
    )


def code_checks(rules: list[CheckRule], code: str) -> list[CheckItem]:
    """Прогоняет требования к коду и возвращает их пунктами разбора."""
    return [
        CheckItem(
            id=rule.id,
            label=rule.label,
            passed=rule_passed(rule, code),
            detail=None if rule_passed(rule, code) else rule.detail,
        )
        for rule in rules
    ]


def _table(result: ExecutionResult) -> TableOutput | None:
    """Табличный вывод запуска, если он есть."""
    for output in result.outputs:
        if isinstance(output, TableOutput):
            return output
    return None


def _printed(result: ExecutionResult) -> str:
    """Печать и значения запуска одной нормализованной строкой.

    Хвостовые пробелы и пустые строки в конце снимаются: они не отличают
    правильный ответ от правильного.
    """
    text = "".join(
        output.text
        for output in result.outputs
        if output.type in {"stream", "value"}
    )
    return "\n".join(line.rstrip() for line in text.splitlines()).strip()


def _rows(table: TableOutput) -> list[tuple[object, ...]]:
    """Строки таблицы в сравнимом виде."""
    return [tuple(row) for row in table.rows[:MAX_COMPARED_ROWS]]


def same_answer(mine: ExecutionResult, reference: ExecutionResult, *, ordered: bool) -> bool:
    """Совпал ли результат читателя с эталонным.

    Сравниваются данные, а не оформление: имена и порядок колонок у верного
    решения могут отличаться от эталонных, и требовать их совпадения значит
    проверять не то. Когда порядок строк по заданию не важен, сравниваются
    мультимножества — иначе честное решение без ORDER BY не зачлось бы.
    """
    my_table, their_table = _table(mine), _table(reference)
    if their_table is not None:
        if my_table is None:
            return False
        my_rows, their_rows = _rows(my_table), _rows(their_table)
        return my_rows == their_rows if ordered else sorted(map(repr, my_rows)) == sorted(
            map(repr, their_rows),
        )
    return _printed(mine) == _printed(reference)


def verdict_of(checks: list[CheckItem], hint: str) -> CheckVerdict:
    """Собирает вердикт из пунктов разбора.

    Подсказка показывается только тогда, когда есть что подсказывать: у
    зачтённого решения она была бы шумом.
    """
    passed = sum(1 for check in checks if check.passed)
    score = passed / len(checks) if checks else 0.0
    if checks and passed == len(checks):
        return CheckVerdict(
            verdict="correct",
            score=1.0,
            checks=checks,
            message="Задание зачтено.",
        )
    return CheckVerdict(
        verdict="partial" if passed else "incorrect",
        score=round(score, 2),
        checks=checks,
        message="Решение пока не сходится с заданием." if passed else "Решение не подходит.",
        hint=hint or None,
    )


def answer_check(
    mine: ExecutionResult | None,
    reference: ExecutionResult,
    *,
    ordered: bool,
) -> CheckItem:
    """Пункт разбора про сам результат."""
    if mine is None:
        return CheckItem(id="result", label="Результат", passed=False, detail=NOT_RUN)
    if mine.status != "success":
        return CheckItem(id="result", label="Результат", passed=False, detail=FAILED)
    matched = same_answer(mine, reference, ordered=ordered)
    return CheckItem(
        id="result",
        label="Результат",
        passed=matched,
        detail=None if matched else MISMATCHED,
    )
