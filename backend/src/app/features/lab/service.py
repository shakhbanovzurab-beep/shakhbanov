"""Сервис интерактивной учебной среды.

Собирает воедино три пути — запуск кода, проверку решения и знания о данных, —
но сам ничего не исполняет: исполнение живёт за швом `LabRunner`, и заменить
заглушку рабочим исполнителем можно, не трогая ни роутер, ни схемы.

Эталон поведения — мок фронтенда (`frontend/src/features/lab/api/mock/`):
интерфейс уже написан под него, и настоящий бэкенд обязан отвечать так же,
иначе первые же подключённые сервисы вскроют дыры в разметке.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Mapping
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import PermissionDeniedError, RateLimitedError
from app.core.logging import get_logger
from app.features.lab import datasets, grading, metrics
from app.features.lab.dataset_schemas import DatasetKind, DatasetSchema, DatasetSummary
from app.features.lab.execution import registry
from app.features.lab.execution.base import (
    LabRunner,
    elapsed_ms_since,
    refused_result,
    unavailable_result,
)
from app.features.lab.execution.python import BrokerRunner
from app.features.lab.identity import Identity
from app.features.lab.limits import (
    COMM_TIMEOUT_SECONDS,
    TIMEOUTS,
)
from app.features.lab.materialize import Magic
from app.features.lab.models import Exercise
from app.features.lab.quotas import LabQuotas
from app.features.lab.schemas import (
    CheckRequest,
    CheckRule,
    CheckVerdict,
    CommRequest,
    ExecuteRequest,
    ExecutionChunk,
    ExecutionDone,
    ExecutionOutputChunk,
    ExecutionResult,
    InputRequest,
    LabLanguage,
)
from app.features.lab.sessions import SessionRegistry

# Проверка заданий переедет из фронтендового мока в базу вместе с моделью
# `Exercise`; до тех пор известных заданий нет ни одного, и вердикт совпадает
# с тем, что мок выдаёт на незнакомый идентификатор.
# Владелец, от имени которого идут внутренние вызовы: проверка решения и
# инструменты агента. Квот у него нет — их считает тот, кто его позвал.
INTERNAL: Final = Identity(owner="internal", keys=())

NOT_CONFIGURED = "Для этого задания проверка ещё не настроена."

# Упал эталон, а не решение читателя: набор данных недоступен или исполнитель
# просел. Назвать это «неверно» значило бы соврать читателю.
CHECK_UNAVAILABLE = "Проверка сейчас недоступна — попробуйте через минуту."

# Кто владеет набором данных. Реляционную базу читает исполнитель SQL,
# объектное хранилище — Spark: знания о данных берутся оттуда же, откуда сами
# данные, и третьего места, где хранится состав таблиц, быть не должно.
OWNER: Final[dict[DatasetKind, LabLanguage]] = {"postgres": "sql", "s3": "pyspark"}

log = get_logger(__name__)


class LabService(LabQuotas):
    """Точка входа эндпоинтов среды."""

    def __init__(
        self,
        runners: Mapping[LabLanguage, LabRunner] | None = None,
        sessions: SessionRegistry | None = None,
        db: AsyncSession | None = None,
    ) -> None:
        self._runners = runners if runners is not None else registry.runners()
        self._sessions = sessions
        # Сессия базы нужна одной проверке решения: задания живут в таблице.
        # Без неё сервис работает — запуск кода к базе не обращается.
        self._db = db
        # Незаконченная уборка. Держится множеством, потому что задача без
        # ссылки на неё может исчезнуть, не доработав.
        self._chores: set[asyncio.Task[None]] = set()
        # Сколько занимали пакеты сессии на прошлой установке: списывать надо
        # прирост, а не весь том заново.
        self._installed: dict[str, int] = {}
        # Ячейки, которые исполняются не в песочнице: `%%sql` считает учебный
        # PostgreSQL, а в сессию читателя едет готовый датафрейм.
        self._magic = Magic(self._runners, self.dataset_schema)

    async def execute(self, request: ExecuteRequest, who: Identity = INTERNAL) -> ExecutionResult:
        """Запускает код, замеряя фактическое время.

        Время меряется здесь, а не в исполнителе: секундомер в шапке ноутбука
        показывает читателю то, сколько он ждал, и исполнитель, забывший его
        заполнить, не должен превращать это в ноль.
        """
        started = time.perf_counter()
        bounded = self._scoped(request, who)
        ticket = await self._admit(bounded, who)
        try:
            result = await self._magic.run(bounded, who)
        finally:
            await self._settle(who, ticket, started, bounded)
        metrics.observe_execution(bounded.language, result.status, time.perf_counter() - started)
        return result.model_copy(
            update={"elapsed_ms": result.elapsed_ms or elapsed_ms_since(started)},
        )

    async def stream(
        self,
        request: ExecuteRequest,
        who: Identity = INTERNAL,
    ) -> AsyncIterator[ExecutionChunk]:
        """Ход выполнения событиями `started` → `output`* → `done`.

        Отказ учёта здесь — не исключение, а событие `done` с ошибкой. К
        первой проверке заголовки ответа уже ушли, и исключение обрывало
        поток молча: клиент видел пустой успешный ответ, повторял запуск
        обычным запросом и упирался в предел частоты. Читателю доставалось
        «среда недоступна» вместо настоящей причины.
        """
        started = time.perf_counter()
        bounded = self._scoped(request, who)
        try:
            ticket = await self._admit(bounded, who)
        except (RateLimitedError, PermissionDeniedError) as refusal:
            yield ExecutionDone(result=refused_result(refusal.message))
            return

        status = "cancelled"
        # Сколько ячейка простояла на `input()`. Это время читателя, а не
        # стенда: пока человек набирает ответ, ядро не считает, и списывать
        # ему минуту раздумий из часового запаса вычислений не за что.
        waited = 0.0
        asked: float | None = None
        try:
            async for chunk in self._magic.chunks(bounded, who):
                if asked is not None:
                    waited += time.perf_counter() - asked
                    asked = None
                if isinstance(chunk, ExecutionOutputChunk) and chunk.output.type == "input":
                    asked = time.perf_counter()
                if isinstance(chunk, ExecutionDone):
                    status = chunk.result.status
                yield chunk
        finally:
            # Списание и снятие отметки в finally: оборванное соединение — это
            # тоже потраченное процессорное время, и не списать его значит
            # сделать обрыв способом считать бесплатно.
            await self._settle(who, ticket, started, bounded, waited)
            metrics.observe_execution(bounded.language, status, time.perf_counter() - started)

    async def comm(self, request: CommRequest, who: Identity = INTERNAL) -> ExecutionResult:
        """Передаёт сообщение виджету в песочницу читателя.

        Ячейкой это не считается — счётчик не растёт, состояние не
        сбрасывается, — но процессорное время тратится настоящее: обработчик
        в Python вправе считать. Поэтому идёт через тот же учёт, что и запуск.
        """
        started = time.perf_counter()
        runner = self._runners.get(request.language)
        if not isinstance(runner, BrokerRunner):
            return unavailable_result()

        scoped = request.model_copy(
            update={"session_id": who.session(f"{request.language}:{request.session_id}")},
        )
        ticket = await self._admit_comm(scoped, who)
        try:
            return await runner.comm(scoped, who.owner, COMM_TIMEOUT_SECONDS * 1000)
        finally:
            await self._settle_comm(who, ticket, started, request.language)

    async def answer(self, request: InputRequest, who: Identity = INTERNAL) -> bool:
        """Отдаёт ячейке ответ читателя на `input()`.

        Ни ячейкой, ни сообщением виджета это не считается: ячейка уже
        считается и уже занимает единственное место в квоте одновременности.
        Проверять её на занятость значило бы отказать ей же — и оставить
        читателя перед полем ввода, которое ничего не отправляет.
        """
        runner = self._runners.get(request.language)
        if not isinstance(runner, BrokerRunner):
            return False
        scoped = request.model_copy(
            update={"session_id": who.session(f"{request.language}:{request.session_id}")},
        )
        if self._sessions is not None:
            await self._sessions.claim(scoped.session_id, who.owner)
        return await runner.answer(scoped, who.owner)

    async def exercise(self, slug: str) -> Exercise | None:
        """Задание по имени; `None` — такого нет или оно снято с публикации."""
        if self._db is None:
            return None
        found: Exercise | None = await self._db.scalar(
            select(Exercise).where(Exercise.slug == slug, Exercise.is_public.is_(True)),
        )
        return found

    async def exercises(
        self,
        *,
        course: str | None = None,
        article: str | None = None,
    ) -> list[Exercise]:
        """Задания курса или материала в порядке следования."""
        if self._db is None:
            return []
        stmt = select(Exercise).where(Exercise.is_public.is_(True))
        if course:
            stmt = stmt.where(Exercise.course == course)
        if article:
            stmt = stmt.where(Exercise.article_slug == article)
        rows = await self._db.scalars(stmt.order_by(Exercise.position))
        return list(rows.all())

    async def check(self, request: CheckRequest, who: Identity = INTERNAL) -> CheckVerdict:
        """Проверяет решение читателя по данным, а не по виду кода.

        Эталон исполняется здесь же и тем же исполнителем: сравнивать не с чем,
        пока запрос не выполнен, и подогнать ответ под проверку поэтому нельзя.

        Требования к коду идут вторым слоем: «выведите пять строк» можно
        выполнить, вписав их руками — результат сойдётся, а задание останется
        нерешённым.
        """
        exercise = await self.exercise(request.exercise_id)
        if exercise is None or not exercise.solution:
            return CheckVerdict(verdict="incorrect", score=0, checks=[], message=NOT_CONFIGURED)

        reference = await self.execute(
            ExecuteRequest(
                language=request.language,
                code=exercise.solution,
                dataset_id=exercise.dataset_id or request.dataset_id,
                # Эталон считается начисто: продолжать состояние сессии
                # читателя значило бы проверять его переменными.
                keep_state=False,
                timeout_ms=exercise.timeout_ms,
            ),
        )
        if reference.status != "success":
            # Упал эталон, а не читатель. Сказать ему «неверно» было бы ложью.
            log.warning("lab_reference_failed", exercise=exercise.slug, status=reference.status)
            return CheckVerdict(
                verdict="incorrect",
                score=0,
                checks=[],
                message=CHECK_UNAVAILABLE,
            )

        mine = request.result
        if mine is None:
            mine = await self.execute(
                ExecuteRequest(
                    language=request.language,
                    code=request.code,
                    dataset_id=exercise.dataset_id or request.dataset_id,
                    keep_state=False,
                    timeout_ms=exercise.timeout_ms,
                ),
                who,
            )

        rules = [CheckRule.model_validate(item) for item in exercise.rules]
        checks = [
            grading.answer_check(mine, reference, ordered=exercise.order_matters),
            *grading.code_checks(rules, request.code),
        ]
        return grading.verdict_of(checks, exercise.hint)

    @staticmethod
    def datasets(course: str | None = None) -> list[DatasetSummary]:
        """Наборы данных, доступные курсу."""
        return datasets.summaries(course)

    async def dataset_schema(self, dataset_id: str) -> DatasetSchema:
        """Полное описание набора: таблицы, связи, файлы, оговорки.

        Состав читается у того, кто набором владеет. Исполнитель, к которому
        набор ещё не подключён, отвечает `None`, и наружу уходит карточка с
        объяснением пустоты, а не выдуманная схема.
        """
        summary = datasets.require(dataset_id)
        described = await self._runners[OWNER[summary.kind]].describe(summary)
        return described or datasets.pending_schema(summary)

    def _scoped(self, request: ExecuteRequest, who: Identity) -> ExecuteRequest:
        """Подрезает бюджет и заменяет имя сессии выведенным ключом.

        Дальше по всей цепочке — в реестре, в метке контейнера, в путях —
        живёт только выведенный ключ. Имя, названное клиентом, не покидает
        этого места.
        """
        bounded = self._bounded(request)
        if bounded.session_id is None:
            return bounded
        # Язык входит в имя до вывода ключа: у Python и PySpark разные
        # контейнеры, и сессия «ноутбук» на двух языках — это две сессии.
        # Без этого переключение языка гасило бы песочницу соседнего.
        named = f"{bounded.language}:{bounded.session_id}"
        return bounded.model_copy(update={"session_id": who.session(named)})

    @staticmethod
    def _bounded(request: ExecuteRequest) -> ExecuteRequest:
        """Подрезает запрошенный бюджет времени потолком стенда.

        Бюджет присылает клиент, а платит за него стенд: без потолка одна
        строка в свойствах виджета оставляла бы контейнер считать сколько
        угодно.
        """
        ceiling = TIMEOUTS[request.language] * 1000
        return request.model_copy(
            update={"timeout_ms": min(request.timeout_ms or ceiling, ceiling)},
        )
