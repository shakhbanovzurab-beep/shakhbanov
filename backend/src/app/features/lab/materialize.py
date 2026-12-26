"""Ячейки, которые исполняются не в песочнице.

Магия `%%sql` живёт здесь, а не в сервисе, по той же причине, по какой
установка пакетов живёт в отдельном контейнере: у запроса другое место
исполнения. Песочница к учебному PostgreSQL не ходит — сети у неё нет вовсе,
и учётных данных тоже, — поэтому запрос считает API, а в сессию читателя
приезжает готовый датафрейм.

Обратной дороги нет и не будет: роль `lab_reader` лишена права на запись, и
поток «Python → SQL» закрыт правами, а не уговором. Результат расчёта
возвращается в другую сессию файлом на общем томе (`lab.put`), а не таблицей
в учебной базе.
"""

import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from typing import Final

from app.features.lab import datasets, frames
from app.features.lab.broker import magic
from app.features.lab.dataset_schemas import DatasetSchema
from app.features.lab.execution.base import (
    MAX_OUTPUT_ROWS,
    LabRunner,
    elapsed_ms_since,
    to_cell,
    unavailable_result,
)
from app.features.lab.execution.python import BrokerRunner
from app.features.lab.execution.sql import PostgresLabRunner
from app.features.lab.identity import Identity
from app.features.lab.limits import MATERIALIZE_MAX_BYTES, MATERIALIZE_MAX_ROWS, TIMEOUTS
from app.features.lab.outputs import ErrorOutput, StreamOutput, TableColumn, TableOutput
from app.features.lab.schemas import (
    ExecuteRequest,
    ExecutionChunk,
    ExecutionDone,
    ExecutionOutputChunk,
    ExecutionResult,
    ExecutionStarted,
    LabLanguage,
)

# Сколько читателей помнить, чтобы не класть каталог заново каждой ячейкой.
CATALOG_MEMORY: Final = 5_000

# Отказы по объёму. Обрезать выдачу здесь нельзя: сумма по половине строк
# выглядит как сумма по всем, и читатель этого не заметит.
TOO_MANY_ROWS: Final = ErrorOutput(
    ename="ResultTooLarge",
    evalue=(
        f"запрос вернул больше {MATERIALIZE_MAX_ROWS} строк — столько в ноутбук не переносится. "
        "Сузьте выборку или сгруппируйте в самом запросе: агрегировать миллион строк "
        "должен SQL, а не датафрейм."
    ),
)
TOO_MANY_BYTES: Final = ErrorOutput(
    ename="ResultTooLarge",
    evalue=(
        f"результат весит больше {MATERIALIZE_MAX_BYTES // (1024 * 1024)} МБ — "
        "столько в память песочницы не поместится. Оставьте нужные колонки "
        "или сузьте выборку."
    ),
)


class Magic:
    """Разбор и исполнение магических ячеек.

    Держит два знания, которых больше нигде нет: где исполняется `%%sql` и
    что читателю уже положен каталог наборов. Оба живут на процесс, а не на
    запрос, — поэтому это объект, а не функция.
    """

    def __init__(
        self,
        runners: Mapping[LabLanguage, LabRunner],
        describe: Callable[[str], Awaitable[DatasetSchema]],
    ) -> None:
        self._runners = runners
        self._describe = describe
        # Кому каталог наборов уже положен и он сам, собранный один раз.
        self._catalogued: set[str] = set()
        self._catalogue: str | None = None

    async def run(self, request: ExecuteRequest, who: Identity) -> ExecutionResult:
        """Одна ячейка целиком — обычная или магическая.

        Путь без потока нужен проверке решений и агенту: им важен результат, а
        не ход выполнения. Магия при этом работает и здесь — иначе `%%sql` в
        задании вёл бы себя иначе, чем в ноутбуке.
        """
        cell = magic.sql_request(request.code)
        runner = self._runners[request.language]
        if cell is None or not isinstance(runner, BrokerRunner):
            return await runner.run(request, who.owner)
        if cell.reset:
            return await self._forget_copy(cell.dataset, who)
        return await self._into_session(cell, request, runner, who)

    async def chunks(
        self,
        request: ExecuteRequest,
        who: Identity,
    ) -> AsyncIterator[ExecutionChunk]:
        """Ход выполнения одной ячейки — обычной или магической.

        `%%sql` идёт не в песочницу: запрос исполняет учебный PostgreSQL, а в
        сессию читателя приезжает готовый датафрейм. Снаружи разницы нет — те
        же события, тот же учёт, тот же вид в панели вывода.
        """
        cell = magic.sql_request(request.code)
        runner = self._runners[request.language]
        if cell is None or not isinstance(runner, BrokerRunner):
            async for chunk in runner.stream(request, who.owner):
                yield chunk
            return

        yield ExecutionStarted()
        result = await self._into_session(cell, request, runner, who)
        for output in result.outputs:
            yield ExecutionOutputChunk(output=output)
        yield ExecutionDone(result=result)

    async def _into_session(
        self,
        cell: magic.SqlCell,
        request: ExecuteRequest,
        runner: BrokerRunner,
        who: Identity,
    ) -> ExecutionResult:
        """Считает `%%sql` на учебной базе и кладёт результат в сессию.

        Три шага, и каждый может отказать по-своему: запрос — ошибкой базы,
        объём — превышением предела, доставка — погасшей песочницей. Все три
        отказа приезжают читателю обычной ошибкой ячейки.
        """
        started = time.perf_counter()
        sql = self._runners["sql"]
        if not isinstance(sql, PostgresLabRunner):
            return unavailable_result()

        fetched = await sql.fetch(
            cell.dataset,
            cell.query,
            MATERIALIZE_MAX_ROWS,
            TIMEOUTS["sql"] * 1000,
            who.owner,
        )
        if fetched.error is not None:
            return ExecutionResult(
                status="error",
                outputs=[fetched.error],
                elapsed_ms=elapsed_ms_since(started),
            )
        if fetched.overflow:
            return ExecutionResult(
                status="error",
                outputs=[TOO_MANY_ROWS],
                elapsed_ms=elapsed_ms_since(started),
            )

        payload = frames.encode(fetched.columns, fetched.rows)
        if len(payload) > MATERIALIZE_MAX_BYTES:
            return ExecutionResult(
                status="error",
                outputs=[TOO_MANY_BYTES],
                elapsed_ms=elapsed_ms_since(started),
            )

        await self._ensure_catalog(runner, who)
        delivered = await runner.bind(
            request.session_id or f"single-{who.owner}",
            who.owner,
            request.language,
            cell.name,
            payload,
        )
        if delivered.status != "success":
            return delivered

        rows = fetched.rows[:MAX_OUTPUT_ROWS]
        return ExecutionResult(
            status="success",
            outputs=[
                StreamOutput(
                    name="stdout",
                    text=(
                        f"«{cell.name}»: строк {len(fetched.rows)}, "
                        f"колонок {len(fetched.columns)} — из набора «{cell.dataset}»\n"
                    ),
                ),
                TableOutput(
                    columns=[TableColumn(name=name) for name in fetched.columns],
                    rows=[[to_cell(value) for value in row] for row in rows],
                    total_rows=len(fetched.rows),
                    truncated=len(fetched.rows) > len(rows),
                    note=cell.dataset,
                ),
            ],
            elapsed_ms=elapsed_ms_since(started),
        )

    async def _forget_copy(self, dataset_id: str, who: Identity) -> ExecutionResult:
        """Возвращает набор к исходному: убирает личную копию читателя.

        Ответ разный, и это важно: «убрал» и «нечего убирать» — разные вещи,
        и читатель, не понявший, была ли у него копия, попробует ещё раз.
        """
        started = time.perf_counter()
        sql = self._runners["sql"]
        if not isinstance(sql, PostgresLabRunner):
            return unavailable_result()
        dropped = await sql.reset(dataset_id, who.owner)
        text = (
            f"Личная копия набора «{dataset_id}» убрана: снова видны общие данные.\n"
            if dropped
            else f"Личной копии набора «{dataset_id}» и не было: данные и так общие.\n"
        )
        return ExecutionResult(
            status="success",
            outputs=[StreamOutput(name="stdout", text=text)],
            elapsed_ms=elapsed_ms_since(started),
        )

    async def _ensure_catalog(self, runner: BrokerRunner, who: Identity) -> None:
        """Кладёт читателю каталог наборов — один раз на процесс.

        Каталог нужен `lab.datasets()` и `lab.schema()` в ячейке: сети у
        песочницы нет, и спросить ей некого. Отправляется на читателя, а не на
        сессию: том, куда он ложится, тоже общий у всех его песочниц.
        """
        if who.owner in self._catalogued:
            return
        # Множество не растёт вечно: читателей за сутки много, а память
        # процесса одна. Потеря отметки стоит одного лишнего запроса.
        if len(self._catalogued) >= CATALOG_MEMORY:
            self._catalogued.clear()
        self._catalogued.add(who.owner)
        await runner.publish_catalog(who.owner, await self._catalog())

    async def _catalog(self) -> str:
        """Каталог наборов одной строкой JSON. Считается один раз на процесс.

        Второго списка наборов здесь не заводится: и сводки, и состав берутся
        оттуда же, откуда их берут эндпоинты витрины.
        """
        if self._catalogue is not None:
            return self._catalogue
        listed = [summary.model_dump(mode="json") for summary in datasets.summaries()]
        schemas: dict[str, object] = {}
        for summary in datasets.summaries():
            if summary.id not in datasets.LOADED:
                continue
            described = await self._describe(summary.id)
            schemas[summary.id] = described.model_dump(mode="json")
        self._catalogue = json.dumps({"datasets": listed, "schemas": schemas}, ensure_ascii=False)
        return self._catalogue
