"""Контракт учебной среды: поток событий и места в квоте."""

import asyncio
from collections.abc import Sequence
from typing import cast

import anyio
from httpx import AsyncClient
from redis.asyncio import Redis

from app.core.errors import RateLimitedError
from app.features.lab.execution.base import LabRunner
from app.features.lab.identity import Identity
from app.features.lab.schemas import ExecuteRequest, ExecutionDone, ExecutionResult, LabLanguage
from app.features.lab.service import LabService
from app.features.lab.sessions import SessionRegistry
from tests.lab_contract.contract_fakes import API, RecordingRunner, _events, only


async def test_stream_goes_started_output_done(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/execute/stream",
        json={"language": "sql", "code": "SELECT 1"},
    )

    events = _events(response.text)
    assert response.status_code == 200
    assert [event["event"] for event in events] == ["started", "output", "done"]


async def test_stream_carries_its_event_name_inside_the_payload(client: AsyncClient) -> None:
    """Разбор на фронте отдаёт наружу один `data`.

    Имя SSE-события при этом отбрасывается, и союз `ExecutionChunk`
    различается полем внутри тела. Событие без него превратило бы
    дискриминант в `undefined`, и поток молча ничего бы не показал.
    """
    response = await client.post(
        f"{API}/execute/stream",
        json={"language": "python", "code": "print(1)"},
    )

    assert all("event" in event for event in _events(response.text))


async def test_stream_ends_with_the_whole_result(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/execute/stream",
        json={"language": "pyspark", "code": "df.show()"},
    )

    done = _events(response.text)[-1]
    assert set(done["result"]) == {"status", "outputs", "elapsed_ms", "execution_count"}


REFUSAL = "Предыдущая ячейка ещё считается. Дождитесь её или остановите."


class RefusingSessions(SessionRegistry):
    """Реестр, который не пускает ни один запуск."""

    def __init__(self) -> None:
        super().__init__(cast("Redis", object()))

    async def ensure_cpu_budget(self, keys: Sequence[str]) -> None:
        """Бюджет цел: отказ проверяется на одновременности."""
        del keys

    async def begin_run(self, owner: str) -> str:
        """Отказывает так же, как при уже считающейся ячейке."""
        del owner
        raise RateLimitedError.after(5, REFUSAL, code="lab_run_in_flight")


class CountingSessions(SessionRegistry):
    """Реестр, помнящий, чьи сессии считались в квоту."""

    def __init__(self) -> None:
        super().__init__(cast("Redis", object()))
        self.counted: list[str] = []

    async def ensure_cpu_budget(self, keys: Sequence[str]) -> None:
        """Бюджет цел: проверяется только квота сессий."""
        del keys

    async def begin_run(self, owner: str) -> str:
        """Пускает всех: одновременность здесь ни при чём."""
        del owner
        return "ticket"

    async def end_run(self, owner: str, ticket: str) -> None:
        """Снятие отметки не проверяется."""
        del owner, ticket

    async def ensure_capacity(self, owner: str, session_id: str) -> None:
        """Запоминает, что эта сессия заняла место в квоте."""
        del owner
        self.counted.append(session_id)

    async def claim(self, session_id: str, owner: str) -> None:
        """Владение не проверяется."""
        del session_id, owner

    async def charge_cpu(self, keys: Sequence[str], seconds: float) -> None:
        """Списание не проверяется."""
        del keys, seconds


async def test_stream_says_why_it_refused(client: AsyncClient) -> None:
    """Отказ внутри потока — событие, а не молчание.

    Заголовки ответа уходят раньше первой проверки, поэтому отказ, брошенный
    исключением, обрывал поток без единого события. Клиент видел пустой
    успешный ответ, переспрашивал обычным запросом — и упирался в предел
    частоты, показывая читателю «среда недоступна» вместо причины.
    """
    del client
    service = LabService(runners=only(RecordingRunner()), sessions=RefusingSessions())
    identity = Identity(owner="reader", keys=("reader",))

    chunks = [
        chunk
        async for chunk in service.stream(
            ExecuteRequest(language="python", code="print(1)", session_id="s1"),
            identity,
        )
    ]

    assert [chunk.event for chunk in chunks] == ["done"]
    done = chunks[0]
    assert isinstance(done, ExecutionDone)
    assert done.result.status == "error"
    assert done.result.outputs[0].evalue == REFUSAL  # type: ignore[union-attr]


async def test_sql_sessions_do_not_take_places_in_the_quota() -> None:
    """Квота считает контейнеры, а не запросы.

    SQL исполняется в общем учебном PostgreSQL и своей песочницы не заводит.
    Место в квоте оно отнимало у ноутбука — при том, что стенду не стоило
    ничего.
    """
    sessions = CountingSessions()
    service = LabService(runners=only(RecordingRunner()), sessions=sessions)
    identity = Identity(owner="reader", keys=("reader",))

    for language in ("sql", "python"):
        await service.execute(
            ExecuteRequest(
                language=cast("LabLanguage", language),
                code="SELECT 1",
                session_id=f"s-{language}",
            ),
            identity,
        )

    assert all("sql" not in session for session in sessions.counted)


class SlowRunner(LabRunner):
    """Исполнитель, который считает дольше, чем читатель готов ждать."""

    async def run(self, request: ExecuteRequest, owner: str) -> ExecutionResult:
        """Не возвращается сам: ячейку останавливают снаружи."""
        del request, owner
        await asyncio.sleep(30)
        return ExecutionResult(status="success")


class TrackingSessions(SessionRegistry):
    """Реестр, помнящий отметки о запусках."""

    def __init__(self) -> None:
        super().__init__(cast("Redis", object()))
        self.begun: list[str] = []
        self.ended: list[str] = []

    async def ensure_cpu_budget(self, keys: Sequence[str]) -> None:
        """Бюджет цел: проверяется снятие отметки."""
        del keys
        await asyncio.sleep(0)

    async def begin_run(self, owner: str) -> str:
        """Отмечает запуск и запоминает отметку."""
        del owner
        await asyncio.sleep(0)
        ticket = f"t{len(self.begun)}"
        self.begun.append(ticket)
        return ticket

    async def end_run(self, owner: str, ticket: str) -> None:
        """Запоминает снятую отметку.

        Ожидание здесь не для вида: настоящий реестр ходит в Redis, а отмена
        доходит именно до ожидания. Без него проверка ничего не проверяет.
        """
        del owner
        await asyncio.sleep(0)
        self.ended.append(ticket)

    async def ensure_capacity(self, owner: str, session_id: str) -> None:
        """Квота не проверяется."""
        del owner, session_id

    async def claim(self, session_id: str, owner: str) -> None:
        """Владение не проверяется."""
        del session_id, owner

    async def charge_cpu(self, keys: Sequence[str], seconds: float) -> None:
        """Списание не проверяется, но тоже ходит в Redis."""
        del keys, seconds
        await asyncio.sleep(0)


async def test_stopped_cell_frees_the_reader() -> None:
    """«Остановить» — это обрыв соединения, и отметка обязана сняться.

    Уборка живёт в `finally`, а отмена запроса кидала отмену на первом же
    ожидании внутри него: отметка о запуске оставалась в Redis до истечения
    срока, и следующие пять минут читатель получал «предыдущая ячейка ещё
    считается» — на ячейку, которой уже не было.
    """
    sessions = TrackingSessions()
    service = LabService(runners=only(SlowRunner()), sessions=sessions)
    identity = Identity(owner="reader", keys=("reader",))
    request = ExecuteRequest(language="python", code="while True: pass", session_id="s1")

    # Обрыв соединения приходит именно так: сервер работает под anyio, и его
    # область отмены снимает задачу заново на каждом ожидании внутри неё —
    # включая ожидания уборки в `finally`.
    with anyio.move_on_after(0.05):
        async for _ in service.stream(request, identity):
            pass
    # Уборка идёт отдельной задачей: даём ей дойти до конца.
    await asyncio.sleep(0.05)

    assert sessions.begun == ["t0"]
    assert sessions.ended == ["t0"]
