"""Шов исполнения кода лаборатории.

Здесь запускается код, присланный читателем. Прямой `exec` или `subprocess`
в процессе API означал бы удалённое выполнение произвольного кода с правами
приложения — вместе с доступом к базе, секретам и внутренней сети. Решение
это уже записано словами в `app/features/leo/sandbox.py`; здесь оно
повторяется для трёх языков среды, а не отменяется.

Поэтому исполнение вынесено за интерфейс `LabRunner`. По умолчанию подключён
`UnavailableLabRunner`: он честно отвечает, что песочница не настроена, и
ничего не запускает. Рабочий исполнитель подключается явно, когда для него
выделено изолированное окружение.
"""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from datetime import date, datetime, time
from decimal import Decimal
from time import perf_counter
from typing import Final

from app.core.logging import get_logger
from app.features.lab.dataset_schemas import DatasetSchema, DatasetSummary
from app.features.lab.outputs import CellValue, ErrorOutput
from app.features.lab.schemas import (
    ExecuteRequest,
    ExecutionChunk,
    ExecutionDone,
    ExecutionOutputChunk,
    ExecutionResult,
    ExecutionStarted,
    LabLanguage,
)

log = get_logger(__name__)

# Бюджет времени на запуск. SQL либо отвечает быстро, либо не отвечает вовсе;
# учебная ячейка на Python считает секунды; Spark поднимает сессию и читает из
# хранилища, поэтому его потолок на порядок выше.
TIMEOUTS: Final[dict[LabLanguage, int]] = {"sql": 10, "python": 30, "pyspark": 120}
MEMORY_LIMIT_MB: Final = 512
# Потолки выдачи. Обрезать надо до сериализации, а не после: запрос без LIMIT
# на учебной базе возвращает миллионы строк, и сборка ответа из них съест
# память API раньше, чем читатель увидит хоть одну.
MAX_OUTPUT_ROWS: Final = 500
MAX_OUTPUT_CHARS: Final = 200_000

# Текст отказа. Тот же по смыслу, что у песочницы блоков Leo: читателю важно
# не «ошибка», а что делать дальше.
UNAVAILABLE_ENAME: Final = "SandboxUnavailable"
UNAVAILABLE_TEXT: Final = (
    "Песочница не настроена на этом стенде. Код можно скопировать и запустить у себя."
)

# Отказ по набору данных. Имя и формулировка те же, что у мока: читатель уже
# видел этот текст на витрине, и менять его при переезде на бэкенд незачем.
DATASET_UNAVAILABLE_ENAME: Final = "DatasetUnavailable"


def dataset_unavailable(dataset_id: str | None) -> ExecutionResult:
    """Отказ: набор данных не подключён к стенду."""
    named = dataset_id or "не выбран"
    return ExecutionResult(
        status="error",
        outputs=[
            ErrorOutput(
                ename=DATASET_UNAVAILABLE_ENAME,
                evalue=f"набор «{named}» подключается вместе с учебным PostgreSQL",
            ),
        ],
    )


# Отказ учёта: квота, одновременность, чужая сессия. Имя ошибки одно на все
# такие случаи — читателю важно не различить их между собой, а прочитать, что
# делать дальше; сама причина приходит текстом.
REFUSED_ENAME: Final = "SandboxBusy"


def refused_result(reason: str) -> ExecutionResult:
    """Отказ по квоте, объяснённый словами.

    Существует потому, что поток событий отвечать кодом состояния уже не
    может: заголовки ответа уходят раньше первой проверки, и отказ, брошенный
    исключением, обрывал поток без единого события. Снаружи это выглядело как
    молчание — а читатель видел «среда недоступна» вместо «дождитесь
    предыдущей ячейки».
    """
    return ExecutionResult(
        status="error",
        outputs=[ErrorOutput(ename=REFUSED_ENAME, evalue=reason)],
    )


def unavailable_result() -> ExecutionResult:
    """Отказ: исполнитель не подключён или не отвечает."""
    return ExecutionResult(
        status="error",
        outputs=[ErrorOutput(ename=UNAVAILABLE_ENAME, evalue=UNAVAILABLE_TEXT)],
    )


class LabRunner(ABC):
    """Исполнитель кода учебной среды.

    Реализация решает, где и как код запускается, но обязана обеспечить для
    каждого запуска: отдельный контейнер, не тот, где живёт API; пользователя
    без прав и корень только на чтение; отсутствие сети — не правило
    фильтрации, а `network_mode: none`, то есть ни одного интерфейса;
    `cap-drop=ALL`, `no-new-privileges` и профиль seccomp; лимиты cgroups по
    процессору, памяти (`MEMORY_LIMIT_MB`), числу процессов и открытых файлов;
    жёсткий таймаут снаружи процесса, а не внутри исполняемого кода; обрезку
    выдачи по `MAX_OUTPUT_ROWS` и `MAX_OUTPUT_CHARS` до сериализации ответа.

    Здесь раньше стояло «отключённую сеть, кроме одного разрешённого адреса —
    учебной БД или хранилища». Это описывало замысел, а не то, что сделано:
    реализация строже, у песочницы нет ни одного адреса. Данные приезжают к
    ней — результатом `%%sql` и файлами общего тома, — а не она за ними.

    Требования перечислены здесь, а не в описании коммита, потому что они
    обязательны для любой реализации, а коммит читают один раз.
    """

    @abstractmethod
    async def run(self, request: ExecuteRequest, owner: str) -> ExecutionResult:
        """Выполняет код и возвращает результат в формате контракта.

        Владелец передаётся явно, а не берётся из запроса: его называет не
        клиент, а сервер — по аккаунту или cookie. Значение, пришедшее в теле
        запроса, владельцем быть не может по определению.
        """

    async def close(self) -> None:
        """Отпускает ресурсы исполнителя при остановке приложения.

        Заглушке отпускать нечего; исполнителю с пулом соединений или живыми
        контейнерами — есть, и звать его должен один и тот же код. Метод
        необязательный намеренно: делать его абстрактным значило бы заставлять
        каждую заглушку писать пустое тело.
        """
        return

    async def describe(self, summary: DatasetSummary) -> DatasetSchema | None:
        """Состав набора данных, если исполнитель умеет его прочитать.

        Знания о данных берутся оттуда же, откуда данные: состав таблиц — из
        каталога PostgreSQL, состав файлов — из футеров parquet. Исполнитель,
        который к набору не подключён, отвечает `None`, и наружу уходит
        карточка с объяснением, а не выдуманная схема.
        """
        del summary
        return None

    async def stream(self, request: ExecuteRequest, owner: str) -> AsyncIterator[ExecutionChunk]:
        """Отдаёт ход выполнения событиями `started` → `output`* → `done`.

        Реализация по умолчанию считает всё разом и пересказывает результат
        кусками: она верна для любого исполнителя и не врёт про порядок
        событий. Исполнитель, умеющий отдавать вывод по мере появления —
        а для Spark это обязательно, — перекрывает метод собственным потоком.
        """
        result = await self.run(request, owner)
        yield ExecutionStarted(execution_count=result.execution_count)
        for output in result.outputs:
            yield ExecutionOutputChunk(output=output)
        yield ExecutionDone(result=result)


class UnavailableLabRunner(LabRunner):
    """Заглушка по умолчанию: ничего не исполняет.

    Возвращает обычную ошибку с говорящим `ename` — в контракте статуса
    `unavailable` нет, и придумывать его значило бы менять `types.ts` ради
    временного состояния стенда. Это осознанный отказ, а не недоделка:
    включать исполнение присланного кода без изолированного окружения нельзя.
    """

    async def run(self, request: ExecuteRequest, owner: str) -> ExecutionResult:
        """Отказывает в выполнении и объясняет причину.

        Сам код в журнал не идёт: это пользовательские данные. Пишется только
        то, по чему потом считают нагрузку, — язык и размер.
        """
        log.info(
            "lab_sandbox_unavailable",
            owner=owner,
            language=request.language,
            code_length=len(request.code),
            dataset_id=request.dataset_id,
        )
        return unavailable_result()


def default_runner() -> LabRunner:
    """Исполнитель по умолчанию.

    Пока не подключено изолированное окружение, возвращается заглушка:
    молчаливое исполнение присланного кода в процессе API недопустимо.
    """
    return UnavailableLabRunner()


def to_cell(value: object) -> CellValue:
    """Приводит значение из базы к тому, что умеет контракт.

    `numeric` приезжает `Decimal`, дата — объектом; в JSON не ложится ни то,
    ни другое, а таблица на фронте ждёт число, строку, булево или NULL. Числа
    уходят числами, а не строками: проверка решений сверяет их с допуском, и
    строковое сравнение спотыкалось бы о разное округление одного среднего.
    """
    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, date | datetime | time):
        return value.isoformat()
    return str(value)


def elapsed_ms_since(started: float) -> int:
    """Сколько миллисекунд прошло с отметки `time.perf_counter()`."""
    return int((perf_counter() - started) * 1000)
