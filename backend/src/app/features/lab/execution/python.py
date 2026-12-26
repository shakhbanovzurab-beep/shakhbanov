"""Исполнитель Python со стороны API: клиент брокера песочниц.

В процессе API не исполняется ничего и не поднимается ничего. API знает один
адрес — unix-сокет брокера на общем томе — и один набор полей: сессия,
владелец, код, бюджет времени. Сокета Docker он не видит, песочниц не видит,
их адресов не знает.

Разделение не формальное. Скомпрометированный API получает ровно этот
интерфейс: запустить ячейку от имени владельца, которого он же и называет.
Ни поднять контейнер по своему описанию, ни дотянуться до чужой песочницы, ни
прочитать образ через Docker API он не может — этих возможностей у него нет,
а не «они запрещены».
"""

import contextlib
from base64 import b64encode
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Final

import httpx
from pydantic import TypeAdapter

from app.core.logging import get_logger
from app.features.lab.execution.base import (
    LabRunner,
    unavailable_result,
)
from app.features.lab.limits import BIND_TIMEOUT_MS, INPUT_WAIT_SECONDS, TIMEOUTS
from app.features.lab.outputs import ErrorOutput
from app.features.lab.schemas import (
    CommRequest,
    ExecuteRequest,
    ExecutionChunk,
    ExecutionDone,
    ExecutionResult,
    InputRequest,
    LabLanguage,
)

log = get_logger(__name__)

# Адрес в строке запроса не значит ничего: соединение идёт по сокету.
BASE: Final = "http://lab-broker"

# Запас поверх бюджета ячейки. Брокер обязан ответить сам — отказом или
# результатом; обрыв соединения читателю ничего не объясняет.
NETWORK_SLACK_SECONDS: Final = 45

# Отказ по занятости приезжает кодом, а не обрывом: у него своё имя, и оно
# не должно превращаться в «песочница не настроена».
BUSY_ENAME: Final = "SandboxBusy"

_CHUNKS: Final[TypeAdapter[ExecutionChunk]] = TypeAdapter(ExecutionChunk)


def lost_result() -> ExecutionResult:
    """Песочница погибла во время счёта: сессия начнётся заново."""
    return ExecutionResult(
        status="error",
        outputs=[
            ErrorOutput(
                ename="SandboxLost",
                evalue=(
                    "Сессия остановилась во время выполнения и будет поднята заново. "
                    "Переменные сброшены — запустите ячейки сначала."
                ),
            ),
        ],
    )


def busy_result(message: str) -> ExecutionResult:
    """Отказ по занятости стенда."""
    return ExecutionResult(
        status="error",
        outputs=[ErrorOutput(ename=BUSY_ENAME, evalue=message)],
    )


@dataclass(frozen=True, slots=True)
class ParkSnapshot:
    """Состояние парка песочниц в тот момент, когда его спросили."""

    active: int
    capacity: int
    waiting: int
    memory: list[float]
    ages: list[float]


class BrokerRunner(LabRunner):
    """Исполнитель Python: песочница на сессию за сокетом брокера."""

    def __init__(self, socket_path: str) -> None:
        self._socket = socket_path
        self._client: httpx.AsyncClient | None = None

    async def run(self, request: ExecuteRequest, owner: str) -> ExecutionResult:
        """Считает ячейку и возвращает результат целиком."""
        result: ExecutionResult | None = None
        async for chunk in self.stream(request, owner):
            if isinstance(chunk, ExecutionDone):
                result = chunk.result
        return result or unavailable_result()

    async def stream(
        self,
        request: ExecuteRequest,
        owner: str,
    ) -> AsyncIterator[ExecutionChunk]:
        """Отдаёт ход выполнения по мере того, как его отдаёт песочница."""
        budget = request.timeout_ms or TIMEOUTS[request.language] * 1000
        order = {
            "session": request.session_id or f"single-{owner}",
            "owner": owner,
            "code": request.code,
            "keep_state": request.keep_state,
            "timeout_ms": budget,
            # Разновидность песочницы называется языком, а не выбирается
            # клиентом: у PySpark свой образ с JVM и свои пределы.
            "flavor": "pyspark" if request.language == "pyspark" else "python",
        }
        opened = False
        try:
            async with self._session().stream(
                "POST",
                "/execute",
                json=order,
                # Установка пакетов идёт минутами и приходит тем же путём,
                # а ячейка на `input()` стоит, пока читатель набирает ответ.
                timeout=budget / 1000 + NETWORK_SLACK_SECONDS + 180 + INPUT_WAIT_SECONDS,
            ) as response:
                if response.status_code >= httpx.codes.BAD_REQUEST:
                    yield ExecutionDone(result=await self._refusal(response))
                    return
                async for line in response.aiter_lines():
                    if line:
                        opened = True
                        yield _CHUNKS.validate_json(line)
        except (httpx.HTTPError, OSError) as exc:
            # Оборванный на середине поток и неотвеченный запрос — разные
            # события, и говорить о них одинаково нельзя. Первое значит, что
            # песочница погибла во время счёта: читатель мог убить её сам,
            # мог кончиться бюджет памяти. Второе — что брокера нет вовсе.
            log.warning(
                "lab_broker_stream_failed" if opened else "lab_broker_unreachable",
                error=type(exc).__name__,
            )
            yield ExecutionDone(result=lost_result() if opened else unavailable_result())

    async def comm(self, request: CommRequest, owner: str, timeout_ms: int) -> ExecutionResult:
        """Передаёт сообщение виджету в песочницу сессии.

        Отдельный путь от запуска ячейки: кода здесь нет, состояние не
        сбрасывается и песочница не поднимается. Отказ означает ровно одно —
        сессии уже нет, и виджету, который рисуется в браузере, отвечать
        некому.
        """
        order = {
            "session": request.session_id,
            "owner": owner,
            "comm_id": request.comm_id,
            "msg_type": request.msg_type,
            "data": request.data,
            "buffers": request.buffers,
            "timeout_ms": timeout_ms,
            "flavor": "pyspark" if request.language == "pyspark" else "python",
        }
        try:
            answer = await self._session().post(
                "/comm",
                json=order,
                timeout=timeout_ms / 1000 + NETWORK_SLACK_SECONDS,
            )
        except (httpx.HTTPError, OSError):
            return unavailable_result()
        if answer.status_code >= httpx.codes.BAD_REQUEST:
            return await self._refusal(answer)
        return ExecutionResult.model_validate(answer.json())

    async def bind(
        self,
        session_id: str,
        owner: str,
        language: LabLanguage,
        name: str,
        payload: bytes,
    ) -> ExecutionResult:
        """Кладёт готовый датафрейм в переменную сессии читателя.

        Данные едут в песочницу, а не песочница за данными: сети у неё нет и
        не будет. Поток Arrow приезжает в base64 — канал брокера построчный.
        """
        order = {
            "session": session_id,
            "owner": owner,
            "name": name,
            "arrow": b64encode(payload).decode(),
            "timeout_ms": BIND_TIMEOUT_MS,
            "flavor": "pyspark" if language == "pyspark" else "python",
        }
        try:
            answer = await self._session().post(
                "/bind",
                json=order,
                timeout=BIND_TIMEOUT_MS / 1000 + NETWORK_SLACK_SECONDS,
            )
        except (httpx.HTTPError, OSError):
            return unavailable_result()
        if answer.status_code >= httpx.codes.BAD_REQUEST:
            return await self._refusal(answer)
        return ExecutionResult.model_validate(answer.json())

    async def publish_catalog(self, owner: str, payload: str) -> None:
        """Кладёт каталог наборов читателю — для `lab.datasets()` в ячейке.

        Молчаливый отказ здесь правильный: каталог — удобство, а не условие
        работы. Не доехал — `lab.datasets()` ответит пустым списком, а ячейка
        читателя всё равно посчитается.
        """
        with contextlib.suppress(httpx.HTTPError, OSError):
            await self._session().post(
                "/catalog",
                json={"owner": owner, "payload": payload},
                timeout=NETWORK_SLACK_SECONDS,
            )

    async def answer(self, request: InputRequest, owner: str) -> bool:
        """Отдаёт ячейке ответ читателя на `input()`.

        Ни кода, ни ячейки: та уже считается и стоит на месте вопроса. Ответ
        только продолжает её — счётчик не растёт, состояние не сбрасывается,
        песочница не поднимается.
        """
        order = {
            "session": request.session_id,
            "owner": owner,
            "text": request.text,
            "flavor": "pyspark" if request.language == "pyspark" else "python",
        }
        try:
            answered = await self._session().post(
                "/input",
                json=order,
                timeout=NETWORK_SLACK_SECONDS,
            )
        except (httpx.HTTPError, OSError):
            return False
        if answered.status_code >= httpx.codes.BAD_REQUEST:
            return False
        return bool(answered.json().get("delivered", False))

    async def packages_bytes(self, owner: str, language: LabLanguage = "python") -> int:
        """Сколько занимают пакеты песочницы. Нужно для списания квоты установки."""
        flavor = "pyspark" if language == "pyspark" else "python"
        try:
            answer = await self._session().get(
                f"/usage/{owner}",
                params={"flavor": flavor},
                timeout=15,
            )
            answer.raise_for_status()
        except (httpx.HTTPError, OSError):
            return 0
        return int(answer.json().get("packages_bytes", 0))

    async def park(self) -> ParkSnapshot:
        """Снимок парка песочниц для метрик."""
        health = await self._session().get("/health", timeout=5)
        health.raise_for_status()
        listed = await self._session().get("/sandboxes", timeout=15)
        listed.raise_for_status()
        state = health.json()
        rows = listed.json()
        return ParkSnapshot(
            active=int(state.get("sandboxes", 0)),
            capacity=int(state.get("capacity", 0)),
            waiting=int(state.get("queue_waiting", 0)),
            memory=[float(row.get("memory_bytes", 0.0)) for row in rows],
            ages=[float(row.get("age_seconds", 0.0)) for row in rows],
        )

    async def drop(self, session_id: str) -> None:
        """Гасит песочницу сессии: «Рестарт» и уборка по квоте."""
        try:
            await self._session().delete(f"/sandboxes/{session_id}", timeout=30)
        except (httpx.HTTPError, OSError) as exc:
            log.warning("lab_broker_drop_failed", error=type(exc).__name__)

    async def available(self) -> bool:
        """Отвечает ли брокер прямо сейчас."""
        try:
            response = await self._session().get("/health", timeout=3)
        except (httpx.HTTPError, OSError):
            return False
        return response.status_code == httpx.codes.OK

    async def close(self) -> None:
        """Закрывает соединение с брокером."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @staticmethod
    async def _refusal(response: httpx.Response) -> ExecutionResult:
        """Переводит отказ брокера в результат, понятный читателю."""
        await response.aread()
        try:
            error = response.json().get("error", {})
        except ValueError:
            error = {}
        message = error.get("message") or "Учебная среда сейчас занята."
        if error.get("code") == "lab_busy":
            return busy_result(message)
        return ExecutionResult(
            status="error",
            outputs=[ErrorOutput(ename="SandboxRefused", evalue=message)],
        )

    def _session(self) -> httpx.AsyncClient:
        """Клиент поверх unix-сокета брокера; создаётся при первом обращении."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                transport=httpx.AsyncHTTPTransport(uds=self._socket),
                base_url=BASE,
            )
        return self._client
