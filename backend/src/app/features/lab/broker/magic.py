"""Магия ячейки: `%pip install` и `%%sql`.

Установка пакетов не получает своего эндпоинта намеренно. Контракт с
интерфейсом зафиксирован, а читатель ноутбука и так знает `%pip install` —
это тот же приём, что в Jupyter, и объяснять его не нужно.

Разбор нарочно узкий: распознаётся ячейка, целиком состоящая из одной строки
установки. Смесь кода и установки не поддерживается, потому что установка идёт
в другом контейнере и в другое время, а ячейка, наполовину выполненная здесь и
наполовину там, ведёт себя непредсказуемо.

`%%sql` устроен так же и по той же причине: запрос исполняется на учебном
PostgreSQL — в процессе API, не в песочнице, — а в сессию читателя приезжает
уже готовый датафрейм. Песочница к базе не ходит и ходить не может: сети у неё
нет вовсе.
"""

import re
from dataclasses import dataclass
from typing import Final

# `%pip install foo bar==1.2` или `!pip install ...`. Ничего сверх этого:
# ни ссылок, ни флагов, ни продолжения строки. Что не разобралось — исполняется
# как обычный код и падает понятной синтаксической ошибкой.
INSTALL: Final = re.compile(
    r"^\s*[%!]pip\s+install\s+(?P<packages>[^\n;&|<>`$()]+?)\s*$",
    re.IGNORECASE,
)


def install_request(code: str) -> list[str] | None:
    """Список пакетов, если ячейка — это установка. Иначе `None`.

    Возвращает разобранные имена, а не исходную строку: дальше по цепочке
    они ещё раз проверяются и собираются заново, и передавать туда текст
    читателя незачем даже проверенным.
    """
    lines = [line for line in code.strip().splitlines() if line.strip()]
    if len(lines) != 1:
        return None
    match = INSTALL.match(lines[0])
    if match is None:
        return None
    return [item for item in match.group("packages").split() if item]


# `%%sql --dataset online_retail --into rfm` и запрос под ней. Флаги
# именованные и оба обязательные: угадывать набор по последнему запуску
# значило бы иногда угадывать неверно, а имя переменной без спроса —
# затирать чужую.
SQL_MAGIC: Final = re.compile(
    r"^\s*%%sql\s+(?P<flags>[^\n]*)$",
    re.IGNORECASE,
)
# Имя набора и имя переменной. Набор — идентификатор каталога, и он всегда
# латиницей. Переменная — имя Python, и латиницей она бывает не всегда:
# половина учебных ячеек написана по-русски, и `--into выручка` должно
# работать так же, как `--into revenue`. Поэтому здесь имя только
# захватывается, а проверяет его сам Python — правилом `isidentifier`.
DATASET_FLAG: Final = re.compile(r"--dataset[=\s]+(?P<value>[A-Za-z_][A-Za-z0-9_]*)")
INTO_FLAG: Final = re.compile(r"--into[=\s]+(?P<value>[^\s]+)")


# Возврат набора к исходному: убрать личную копию читателя. Флаг без
# значения, и запроса под ним не бывает — это не запрос, а отмена правок.
RESET_FLAG: Final = re.compile(r"--reset(\s|$)")


@dataclass(frozen=True, slots=True)
class SqlCell:
    """Разобранная ячейка `%%sql`: куда сходить и что с этим делать."""

    dataset: str
    name: str = ""
    query: str = ""
    # Не запрос, а отмена: личная копия набора убирается, и читатель снова
    # видит общие данные.
    reset: bool = False


def sql_request(code: str) -> SqlCell | None:
    """Разбирает ячейку `%%sql`, если это она. Иначе `None`.

    Разбор идёт до отправки в песочницу — там исполнить его нечем: сети у неё
    нет, учётных данных к базе тоже, и так задумано. Ячейка целиком
    принадлежит магии: первая строка — флаги, остальное — запрос. Смеси кода и
    запроса нет по той же причине, что и у `%pip install`, — половина ячейки
    исполнялась бы в одном месте, половина в другом.
    """
    head, _, query = code.strip().partition("\n")
    match = SQL_MAGIC.match(head)
    if match is None:
        return None
    flags = match.group("flags")
    dataset = DATASET_FLAG.search(flags)
    if dataset is None:
        return None
    if RESET_FLAG.search(flags):
        return SqlCell(dataset=dataset.group("value"), reset=True)
    into = INTO_FLAG.search(flags)
    if into is None or not into.group("value").isidentifier() or not query.strip():
        return None
    return SqlCell(dataset=dataset.group("value"), name=into.group("value"), query=query.strip())
