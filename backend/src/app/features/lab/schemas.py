"""Формы данных интерактивной учебной среды.

Контракт задаёт фронтенд: `frontend/src/features/lab/types.ts` — источник
истины, модели здесь повторяют его поле в поле. Расхождение проявится не в
CI, а в браузере, поэтому форму сторожит набор `tests/lab_contract/`.

Регистр на проводе — snake_case целиком, включая запросы. `alias_generator`
на request-моделях рассматривался и отвергнут: он оставляет в трафике сразу
две конвенции, и читающему приходится помнить, какая сторона какую называет.

Вывод намеренно повторяет модель Jupyter (`stream`, `execute_result`,
`display_data`, `error`): та же форма ложится и на SQL, и на Spark, и второй
реализации таблиц, картинок и трейсбеков не требует.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.features.lab.outputs import LabOutput
from app.features.leo.blocks import Block

MAX_CODE_CHARS = 20_000
MAX_QUESTION_CHARS = 4000
# Ответ на `input()`. Строка, а не файл: читатель вводит число, слово или
# фразу, и всё, что длиннее твита, набирают не в поле ввода ячейки.
MAX_INPUT_CHARS = 4000

LabLanguage = Literal["python", "sql", "pyspark"]

# `timeout` и `cancelled` отделены от `error` намеренно: читателю показывают
# разное — «долго считалось», «вы остановили сами» и «код упал». Статуса
# `unavailable` в контракте нет: недоступность песочницы приезжает обычной
# ошибкой с говорящим `ename`, как это уже делает мок с `DatasetUnavailable`.
ExecutionStatus = Literal["success", "error", "timeout", "cancelled"]


# Состояние задания у читателя. Повторяет `ExercisePhase` из `types.ts`:
# машина состояний живёт во фронтенде, но агенту нужно знать, на чём читатель
# остановился, — иначе он предложит решать уже зачтённое.
ExercisePhase = Literal[
    "not_started",
    "editing",
    "running",
    "executed",
    "failed",
    "incorrect",
    "partial",
    "correct",
    "hinted",
    "completed",
]


# --- Вывод ---------------------------------------------------------------


class CommRequest(BaseModel):
    """Сообщение виджета из браузера в ядро.

    Отдельно от запуска ячейки намеренно: код здесь не исполняется, состояние
    сессии не сбрасывается, счётчик ячеек не растёт. Читатель двигает ползунок
    — в ядре срабатывает обработчик, и его вывод возвращается тем же способом,
    что вывод ячейки.
    """

    language: LabLanguage = "python"
    session_id: Annotated[str, Field(min_length=1, max_length=128)]
    comm_id: Annotated[str, Field(min_length=1, max_length=128)]
    msg_type: Literal["comm_msg", "comm_close"] = "comm_msg"
    data: dict[str, Any] = Field(default_factory=dict)
    buffers: list[str] = Field(default_factory=list)


class InputRequest(BaseModel):
    """Ответ читателя на `input()` — из браузера в ядро.

    Отдельным запросом, а не в теле запуска: ячейка к этому времени уже
    считается, и её поток занят выводом. Ячейка не начинается заново и в
    счётчике не отражается — она просто продолжается с того места, где
    остановилась.
    """

    language: LabLanguage = "python"
    session_id: Annotated[str, Field(min_length=1, max_length=128)]
    text: Annotated[str, Field(max_length=MAX_INPUT_CHARS)]


class InputAccepted(BaseModel):
    """Дошёл ли ответ до ячейки.

    Не ошибка, а признак: ячейка могла кончиться, пока читатель набирал, и
    отвечать в этом случае уже некому. Браузеру этого достаточно, чтобы
    убрать поле ввода и не ждать продолжения.
    """

    delivered: bool


class ExecutionResult(BaseModel):
    """Результат одного запуска.

    `outputs` упорядочен: печать, таблица и картинка идут в том порядке, в
    каком их выдал код, как в настоящем ноутбуке.
    """

    status: ExecutionStatus
    outputs: list[LabOutput] = Field(default_factory=list)
    elapsed_ms: int = 0
    # Номер запуска: рисуется как `In [7]` и переживает перезапуск ядра.
    execution_count: int | None = None


# --- Запуск --------------------------------------------------------------


class ExecuteRequest(BaseModel):
    """Запрос на выполнение кода."""

    language: LabLanguage
    code: Annotated[str, Field(min_length=1, max_length=MAX_CODE_CHARS)]
    # Датасет, против которого исполняется код: база для SQL, бакет для Spark.
    dataset_id: Annotated[str | None, Field(max_length=64)] = None
    # По идентификатору сессии нумеруются запуски и, если попрошено,
    # продолжается состояние переменных.
    session_id: Annotated[str | None, Field(max_length=128)] = None
    # Ноутбуку продолжение нужно: ячейки делят переменные. Одиночному заданию
    # нет — иначе удалённая из кода переменная продолжала бы жить, и решение
    # проходило бы проверку по ошибке.
    keep_state: bool = False
    # Бэкенд вправе прислать `timeout` раньше запрошенного.
    timeout_ms: Annotated[int | None, Field(ge=1)] = None


class ExecutionStarted(BaseModel):
    """Событие потока `started`.

    Имя события лежит в теле, а не только в поле `event:` протокола: разбор
    на фронте (`shared/lib/sse.ts`) отдаёт наружу один `data`, и союз
    `ExecutionChunk` различается именно этим полем.
    """

    event: Literal["started"] = "started"
    execution_count: int | None = None


class ExecutionOutputChunk(BaseModel):
    """Событие потока `output`: очередная порция вывода."""

    event: Literal["output"] = "output"
    output: LabOutput


class ExecutionDone(BaseModel):
    """Событие потока `done`: запуск закончен, результат целиком."""

    event: Literal["done"] = "done"
    result: ExecutionResult


ExecutionChunk = Annotated[
    ExecutionStarted | ExecutionOutputChunk | ExecutionDone,
    Field(discriminator="event"),
]


# --- Задания -------------------------------------------------------------


class CheckItem(BaseModel):
    """Итог проверки одного требования задания."""

    id: str
    label: str
    passed: bool
    # Почему не зачтено. У пройденной проверки пусто.
    detail: str | None = None


class CheckVerdict(BaseModel):
    """Вердикт проверки решения."""

    verdict: Literal["correct", "partial", "incorrect"]
    # Доля выполненных требований, 0…1. Рисуется полоской, а не числом.
    score: Annotated[float, Field(ge=0, le=1)]
    checks: list[CheckItem] = Field(default_factory=list)
    message: str
    # Подсказка от проверяющего: куда смотреть. Не решение.
    hint: str | None = None


class ExerciseRead(BaseModel):
    """Задание в том виде, в каком его получает браузер.

    Здесь нет ни эталонного решения, ни правил проверки, ни признака порядка
    строк — и это не оплошность, а сама суть схемы: то, чего в ней нет, не
    может утечь. Форма повторяет `ExerciseDefinition` из `types.ts`.
    """

    id: str
    language: LabLanguage
    title: str
    statement: str
    requirements: list[str] = Field(default_factory=list)
    starter_code: str = ""
    dataset_id: str | None = None
    hints: list[str] = Field(default_factory=list)
    timeout_ms: int | None = None
    course: str | None = None
    article_slug: str | None = None


class CheckRule(BaseModel):
    """Требование к самому коду, а не к его результату.

    Кода в правиле нет: оно описывает, какие слова обязаны встретиться.
    `mentions` ищет мимо строковых литералов — `WHERE country = 'Brazil'` не
    должно засчитывать проверку на слово `country`, если оно попалось только
    внутри кавычек. `contains` ищет где угодно: у PySpark имена колонок живут
    именно в строках — `groupBy("payment_type")`.

    Наружу не уходит: правило проверки — это половина ответа на задание.
    """

    id: str
    label: str
    detail: str
    mentions: list[str] = Field(default_factory=list)
    contains: list[str] = Field(default_factory=list)


class CheckRequest(BaseModel):
    """Запрос на проверку решения."""

    exercise_id: Annotated[str, Field(min_length=1, max_length=128)]
    language: LabLanguage
    code: Annotated[str, Field(min_length=1, max_length=MAX_CODE_CHARS)]
    dataset_id: Annotated[str | None, Field(max_length=64)] = None
    # Результат последнего запуска: проверять по нему дешевле, чем считать заново.
    result: ExecutionResult | None = None


# --- Leo -----------------------------------------------------------------


class LabExerciseBrief(BaseModel):
    """Условие задания в том объёме, в каком его видит агент."""

    id: str
    title: str
    statement: str
    requirements: list[str] = Field(default_factory=list)


class LabLeoContext(BaseModel):
    """Контекст, в котором Leo отвечает внутри лаборатории.

    Собирается интерфейсом на каждый вопрос: агент не хранит состояние
    редактора и не догадывается, что читатель сейчас видит.
    """

    language: LabLanguage
    course: Annotated[str | None, Field(max_length=128)] = None
    article_slug: Annotated[str | None, Field(max_length=200)] = None
    article_title: Annotated[str | None, Field(max_length=300)] = None
    exercise: LabExerciseBrief | None = None
    dataset_id: Annotated[str | None, Field(max_length=64)] = None
    # Код в редакторе на момент вопроса — вместе с ним Leo видит попытку.
    code: Annotated[str, Field(max_length=MAX_CODE_CHARS)] = ""
    # Последний запуск: по ошибке Leo объясняет причину, не переспрашивая.
    last_result: ExecutionResult | None = None
    # Диалект или рантайм: `postgres 16`, `python 3.12`, `pyspark 3.5`.
    runtime: Annotated[str | None, Field(max_length=64)] = None


class LeoCodeSuggestion(BaseModel):
    """Предложение кода: его читатель одной кнопкой отправляет в редактор."""

    id: str
    language: LabLanguage
    code: str
    # Чем предложение отличается от текущего кода.
    intent: Literal["solution", "fix", "hint", "explain"]
    title: str | None = None


class LabLeoReply(BaseModel):
    """Ответ Leo внутри лаборатории."""

    id: str
    blocks: list[Block] = Field(default_factory=list)
    suggestions: list[LeoCodeSuggestion] = Field(default_factory=list)


class LabLeoRequest(BaseModel):
    """Вопрос к Leo из блока лаборатории."""

    question: Annotated[str, Field(min_length=1, max_length=MAX_QUESTION_CHARS)]
    context: LabLeoContext
    conversation_id: Annotated[str | None, Field(max_length=64)] = None
