"""Исполнение SQL на учебном PostgreSQL.

Кода в процессе API здесь не исполняется: запрос уходит на отдельный сервер,
и границей изоляции служит не контейнер-песочница, а права роли. Для SQL это
не послабление, а более крепкая защита: разбор текста запроса обходится
комментарием, регистром и кодировкой, а отсутствующий грант обойти нечем.

Роль `lab_reader` заведена в `deploy/sql/lab/00-role.sql`, права выданы в
`20-grants.sql`. Проверено: с выключенным вручную
`default_transaction_read_only` запись всё равно упирается в «permission
denied for table», DDL — в «must be owner», временная таблица — в «permission
denied to create temporary tables». Параметр сессии остаётся первой линией, но
защитой не считается — его можно выключить самому себе.

Расширенный протокол даёт ещё одну границу даром: подготовленный запрос не
принимает две команды сразу, и `SELECT 1; DROP TABLE rental` отвергается
разбором, не доходя до прав.
"""

import asyncio
from collections import OrderedDict
from dataclasses import dataclass, field
from time import perf_counter
from typing import Final

import asyncpg

from app.core.logging import get_logger
from app.features.lab import datasets, introspect
from app.features.lab.dataset_schemas import DatasetSchema, DatasetSummary
from app.features.lab.execution.base import (
    MAX_OUTPUT_ROWS,
    LabRunner,
    dataset_unavailable,
    elapsed_ms_since,
    to_cell,
)
from app.features.lab.execution.sql_pools import PostgresPools
from app.features.lab.limits import (
    WORKSPACE_TTL_HOURS,
)
from app.features.lab.outputs import ErrorOutput, StreamOutput, TableColumn, TableOutput
from app.features.lab.schemas import ExecuteRequest, ExecutionResult
from app.features.lab.workspaces import WorkspaceLimitError, Workspaces, workspace_name

log = get_logger(__name__)


# SQLSTATE отмены по таймауту. PostgreSQL сообщает им и об отмене запроса
# извне, но для читателя это одно и то же: «не досчиталось за отведённое».
QUERY_CANCELED: Final = "57014"

# Отказ в записи: нет права и «только чтение» у транзакции. Для читателя это
# один и тот же случай, и объяснять его надо не кодом состояния.
READ_ONLY_STATES: Final = frozenset({"42501", "25006"})
READ_ONLY_HINT: Final = (
    "Учебная база открыта только на чтение — так задумано: она общая для всех, "
    "и запись одного портила бы разбор остальным. Считайте в ячейке: "
    "«%%sql --dataset … --into имя» перенесёт результат запроса в датафрейм, "
    'а «lab.put("имя", df)» отдаст его сессии на другом языке.'
)


def _error_of(exc: asyncpg.PostgresError) -> ErrorOutput:
    """Переводит ошибку PostgreSQL в вывод контракта.

    Имя ошибки — то, которым её называет сам PostgreSQL: читатель ищет
    «UndefinedTable» и «syntax error» теми же словами, какими их произносит
    сервер. SQLSTATE, подробности и позиция кладутся рядом — без них
    сообщение «ошибка запроса» ничего не объясняет.
    """
    lines = [f"SQLSTATE {exc.sqlstate}"] if exc.sqlstate else []
    if exc.sqlstate in READ_ONLY_STATES:
        lines.append(READ_ONLY_HINT)
    for label, value in (
        ("Подробности", getattr(exc, "detail", None)),
        ("Подсказка сервера", getattr(exc, "hint", None)),
        ("Позиция", getattr(exc, "position", None)),
    ):
        if value:
            lines.append(f"{label}: {value}")
    return ErrorOutput(ename=type(exc).__name__, evalue=str(exc), traceback=lines)


def _refused_write(result: ExecutionResult) -> bool:
    """Отказала ли база именно в записи."""
    return any(
        output.type == "error" and any(state in line for line in output.traceback)
        for output in result.outputs
        if isinstance(output, ErrorOutput)
        for state in (f"SQLSTATE {code}" for code in READ_ONLY_STATES)
    )


def _reported(status: str, started: float) -> ExecutionResult:
    """Ответ сервера на изменение: «DELETE 15», «CREATE TABLE»."""
    return ExecutionResult(
        status="success",
        outputs=[StreamOutput(name="stdout", text=f"{status}\n")],
        elapsed_ms=elapsed_ms_since(started),
    )


def _forked(dataset_id: str) -> StreamOutput:
    """Сообщение о том, что у читателя появилась своя копия набора."""
    return StreamOutput(
        name="stdout",
        text=(
            f"Набор «{dataset_id}» скопирован лично вам: пишите что угодно, "
            f"соседи этого не увидят. Копия живёт {WORKSPACE_TTL_HOURS} часа и "
            "обнуляется сама; вернуть исходное раньше — «%%sql --dataset "
            f"{dataset_id} --reset».\n"
        ),
    )


@dataclass(frozen=True, slots=True)
class Fetched:
    """Строки запроса, приготовленные для материализации.

    Отказ здесь не исключение, а поле: причин у него две — ошибка базы и
    слишком большая выдача, — и обе читателю показываются одинаково, обычной
    ошибкой ячейки.
    """

    columns: list[str] = field(default_factory=list)
    rows: list[list[object]] = field(default_factory=list)
    error: ErrorOutput | None = None
    # Строк больше предела. Обрезанную выдачу отдавать нельзя: сумма по
    # половине строк выглядит как сумма по всем, и читатель не заметит.
    overflow: bool = False


class PostgresLabRunner(PostgresPools, LabRunner):
    """Исполнитель SQL: пул на каждую учебную базу.

    Пул создаётся при первом обращении к набору и живёт до остановки
    приложения. Наборов немного, соединения дешёвые, а поднимать пул на
    каждый запуск значило бы платить рукопожатием за каждое нажатие
    «Выполнить».
    """

    def __init__(
        self,
        dsn: str,
        author_dsn: str | None = None,
        workspaces: Workspaces | None = None,
    ) -> None:
        self._dsn = dsn
        # Строка под ролью, которой читатель пишет в свою копию. Её нет —
        # значит копий на стенде нет вовсе, и учебная база остаётся только
        # для чтения: это законное состояние, а не поломка.
        self._author_dsn = author_dsn
        self._workspaces = workspaces
        self._pools: dict[str, asyncpg.Pool] = {}
        self._personal: OrderedDict[str, asyncpg.Pool] = OrderedDict()
        self._lock = asyncio.Lock()

    @property
    def workspaces(self) -> Workspaces | None:
        """Личные копии наборов, если стенд их поддерживает."""
        return self._workspaces

    async def run(self, request: ExecuteRequest, owner: str) -> ExecutionResult:
        """Выполняет запрос против учебной базы набора.

        Читается общая база — она одна на всех и открыта только на чтение.
        Запись в неё запрещена правами, и это не обходится: PostgreSQL
        отвечает отказом раньше, чем что-либо изменится. Такой отказ здесь не
        конец, а развилка — у читателя заводится своя копия набора, и запрос
        повторяется уже в ней.

        Различать чтение и запись разбором текста нельзя: комментарий,
        регистр и кодировка обходят любую проверку. Поэтому решает сервер:
        отказал в записи — значит, это была запись.
        """
        if request.dataset_id is None or request.dataset_id not in datasets.LOADED:
            return dataset_unavailable(request.dataset_id)

        personal = await self._personal_name(request.dataset_id, owner)
        if personal is not None:
            return await self._attempt(request, personal, mine=True)

        first = await self._attempt(request, request.dataset_id, mine=False)
        if not _refused_write(first) or self._workspaces is None:
            return first
        return await self._fork(request, owner)

    async def _attempt(
        self,
        request: ExecuteRequest,
        database: str,
        *,
        mine: bool,
    ) -> ExecutionResult:
        """Одна попытка: общая база на чтение или личная копия на запись."""
        started = perf_counter()
        limit = MAX_OUTPUT_ROWS
        try:
            pool = await self._pool(database) if not mine else await self._personal_pool(database)
            async with pool.acquire() as connection, connection.transaction(readonly=not mine):
                await self._apply_timeouts(connection, request)
                statement = await connection.prepare(request.code)
                columns = [
                    TableColumn(name=attribute.name, type=attribute.type.name)
                    for attribute in statement.get_attributes()
                ]
                if not columns:
                    # Не запрос, а изменение: `INSERT`, `DROP`, `CREATE`.
                    # Показывать пустую таблицу нечестно — читателю нужен
                    # ответ сервера, тот самый «DELETE 15».
                    await statement.fetch()
                    return _reported(statement.get_statusmsg(), started)
                cursor = await statement.cursor()
                # На одну строку больше потолка: только так видно, что выдача
                # обрезана, и при этом лишнего в память не приезжает.
                fetched = await cursor.fetch(limit + 1)
                truncated = len(fetched) > limit
                rows = [[to_cell(value) for value in row] for row in fetched[:limit]]
                total = await self._total(connection, request.code) if truncated else len(rows)
        except asyncpg.PostgresError as exc:
            status = "timeout" if exc.sqlstate == QUERY_CANCELED else "error"
            return ExecutionResult(
                status=status,
                outputs=[_error_of(exc)],
                elapsed_ms=elapsed_ms_since(started),
            )

        return ExecutionResult(
            status="success",
            outputs=[
                TableOutput(
                    columns=columns,
                    rows=rows,
                    total_rows=total,
                    truncated=truncated,
                    note=request.dataset_id,
                ),
            ],
            elapsed_ms=elapsed_ms_since(started),
        )

    async def _fork(self, request: ExecuteRequest, owner: str) -> ExecutionResult:
        """Заводит читателю копию набора и повторяет в ней запрос.

        Первая попытка ничего не изменила: она шла в транзакции только для
        чтения, и сервер отказал до единой записи. Поэтому повтор безопасен.
        """
        started = perf_counter()
        dataset = request.dataset_id or ""
        assert self._workspaces is not None  # noqa: S101 — проверено вызывающим
        try:
            database = await self._workspaces.ensure(dataset, owner)
        except WorkspaceLimitError as refusal:
            return ExecutionResult(
                status="error",
                outputs=[ErrorOutput(ename="WorkspaceLimit", evalue=str(refusal))],
                elapsed_ms=elapsed_ms_since(started),
            )
        except asyncpg.PostgresError as exc:
            log.warning("lab_workspace_failed", dataset=dataset, error=type(exc).__name__)
            return ExecutionResult(
                status="error",
                outputs=[_error_of(exc)],
                elapsed_ms=elapsed_ms_since(started),
            )

        done = await self._attempt(request, database, mine=True)
        return done.model_copy(update={"outputs": [_forked(dataset), *done.outputs]})

    async def reset(self, dataset_id: str, owner: str) -> bool:
        """Возвращает набор к исходному: убирает личную копию читателя."""
        if self._workspaces is None:
            return False
        dropped = await self._workspaces.drop(dataset_id, owner)
        pool = self._personal.pop(workspace_name(dataset_id, owner), None)
        if pool is not None:
            await pool.close()
        return dropped

    async def fetch(
        self,
        dataset_id: str,
        query: str,
        limit: int,
        timeout_ms: int,
        owner: str = "",
    ) -> Fetched:
        """Читает результат запроса целиком — для переноса в песочницу.

        Отдельный путь от `run`, а не его настройка. У `run` задача показать:
        он режет выдачу по потолку экрана и считает, сколько строк осталось за
        краем. Здесь задача перенести: строки едут все до одной, значения — в
        своих типах, без перевода в JSON, а превышение предела означает отказ,
        а не обрезку.
        """
        if dataset_id not in datasets.LOADED:
            return Fetched(error=dataset_unavailable(dataset_id).outputs[0])  # type: ignore[arg-type]

        # Читается то же, что видит читатель в ячейке: если у него есть своя
        # копия набора, перенос обязан взять её. Иначе `%%sql --into` отдал бы
        # в датафрейм данные до его собственных правок.
        personal = await self._personal_name(dataset_id, owner) if owner else None
        try:
            pool = (
                await self._personal_pool(personal)
                if personal is not None
                else await self._pool(dataset_id)
            )
            async with pool.acquire() as connection, connection.transaction(readonly=True):
                await self._apply_timeouts(
                    connection,
                    ExecuteRequest(language="sql", code=query, timeout_ms=timeout_ms),
                )
                statement = await connection.prepare(query)
                columns = [attribute.name for attribute in statement.get_attributes()]
                cursor = await statement.cursor()
                # На одну строку больше предела: только так видно, что предел
                # перейден, и лишнего в память не приезжает.
                fetched = await cursor.fetch(limit + 1)
        except asyncpg.PostgresError as exc:
            return Fetched(error=_error_of(exc))

        if len(fetched) > limit:
            return Fetched(overflow=True)
        return Fetched(columns=columns, rows=[list(row) for row in fetched])

    async def describe(self, summary: DatasetSummary) -> DatasetSchema | None:
        """Схема набора из каталога PostgreSQL; `None` — база не поднята."""
        if summary.id not in datasets.LOADED:
            return None
        async with self.acquire(summary.id) as connection:
            return await introspect.cached_schema(
                connection,
                summary,
                datasets.caveats_of(summary.id),
            )

    @staticmethod
    async def _total(
        connection: asyncpg.Connection,
        query: str,
    ) -> int:
        """Считает, сколько строк вернул бы запрос целиком.

        Нужен только когда выдача обрезана: панель пишет «показано N из M», и
        без настоящего M эта строка вводила бы в заблуждение. Запрос
        выполняется второй раз — на учебных данных это дёшево, а побочных
        действий у него быть не может: роль умеет только читать.

        Перенос строки перед скобкой обязателен: запрос, оканчивающийся
        комментарием `--`, иначе съел бы закрывающую скобку.
        """
        # S608 здесь по существу верен и потому не молчит: запрос собирается
        # из пользовательского текста. Параметром его не передать — это не
        # значение, а сам запрос; ради этого система и существует. Защита не в
        # экранировании, а в правах роли: писать она не умеет ничем, включая
        # то, что читатель мог бы сюда вписать.
        wrapped = f"SELECT count(*) FROM (\n{query.rstrip().rstrip(';')}\n) AS lab_total"  # noqa: S608  # nosec B608
        total = await connection.fetchval(wrapped)
        return int(total or 0)
