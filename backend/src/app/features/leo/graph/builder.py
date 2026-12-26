"""Сборка графа Leo.

Граф собирается явно: узлы, рёбра и развилки. Цикл виден целиком, и его не
надо вычитывать из тела функции, как это было у прежнего `for`:

    observe → plan → reason → act → execute ┐
                              act → delegate ┤→ inspect → verify → reason
                              act ───────────┴──────────────────→ respond

Ключевое здесь — что к ответу нет пути мимо `verify`. И после инструментов, и
когда модель считает, что готова отвечать словами, решение принимает он: иначе
«готово» уезжало бы читателю без единого исполненного результата.

Статического ребра из `act` нет намеренно. Узел маршрутизирует `Command`, а
`Command` добавляет ребро поверх статических, не вместо них: оставь здесь
`add_edge`, и после каждого решения выполнялись бы обе ветки сразу.
"""

import asyncio
import time
from collections.abc import Awaitable
from typing import Any, Protocol

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from opentelemetry import trace

from app.core.config import settings
from app.core.logging import get_logger
from app.core.metrics import observe_leo_node
from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.nodes import (
    act,
    delegate,
    execute,
    inspect,
    observe,
    plan,
    reason,
    respond,
    verify,
)
from app.features.leo.graph.state import LeoState

log = get_logger(__name__)
tracer = trace.get_tracer(__name__)

class Node(Protocol):
    """Узел графа так, как его вызывает LangGraph.

    Протокол, а не `Callable`: у `Callable` параметры только позиционные, а
    LangGraph передаёт `runtime` именованным — обёртка с таким типом не
    подошла бы ни под одну перегрузку `add_node`.
    """

    def __call__(self, state: LeoState, runtime: Runtime[LeoContext]) -> Awaitable[Any]:
        """Исполняет узел и возвращает обновление состояния или `Command`."""
        ...


def observed(name: str, node: Node) -> Node:
    """Оборачивает узел спаном, замером длительности и потолком времени.

    В одном месте, а не в каждом узле: ни наблюдаемость, ни предохранители не
    должны проступать в коде, который решает задачу. Замер стоит в `finally` —
    упавший узел это тоже потраченное время, и не записать его значит потерять
    именно тот случай, ради которого метрику и заводят.

    Потолок здесь — последний из четырёх, что требует §11. У обращения к
    модели свои таймауты, у инструмента — свой, у запуска кода — свой, и до
    этого дело доходит, только если завис кто-то, о ком не подумали. Тогда
    лучше оборвать ход с объяснением, чем держать читателя перед панелью,
    которая молчит.

    Прерывание сюда не попадает: `interrupt` возбуждает исключение сразу, а не
    ждёт человека, — иначе потолок срабатывал бы на каждом подтверждении.
    """

    async def run(state: LeoState, runtime: Runtime[LeoContext]) -> Any:
        started = time.perf_counter()
        with tracer.start_as_current_span(f"leo.node.{name}"):
            try:
                async with asyncio.timeout(settings.leo_node_seconds):
                    return await node(state, runtime)
            except TimeoutError:
                log.warning("leo_node_timeout", node=name, seconds=settings.leo_node_seconds)
                raise
            finally:
                observe_leo_node(name, time.perf_counter() - started)

    return run

# Собранный граф вместе со своими параметрами: состояние и зависимости узлов.
# Псевдоним нужен, чтобы не повторять четырёхэтажную запись в каждой подписи.
LeoGraph = CompiledStateGraph[LeoState, LeoContext, Any, Any]
Checkpointer = BaseCheckpointSaver[Any]


def build(checkpointer: Checkpointer | None = None) -> LeoGraph:
    """Собирает и компилирует граф.

    Чекпоинтер передаётся снаружи: приложение отдаёт постоянный на PostgreSQL,
    тест — свой, в памяти. Скомпилированный граф без чекпоинтера тоже
    работает, но не переживает обрыва.
    """
    builder = StateGraph(LeoState, context_schema=LeoContext)
    # Назначения узлов с `Command` объявлены явно. Обёртка со спаном стирает
    # аннотацию `Command[Literal[...]]`, по которой LangGraph их выводит сам, —
    # и без этого списка граф держался бы на том, что назначение разрешается
    # в рантайме. Заодно все развилки видно в одном месте.
    routes: dict[str, tuple[str, ...]] = {
        "act": ("execute", "delegate", "verify"),
        "delegate": ("delegate", "execute", "inspect"),
        "verify": ("plan", "reason", "respond"),
    }
    for name, node in (
        ("observe", observe),
        ("plan", plan),
        ("reason", reason),
        ("act", act),
        ("execute", execute),
        ("delegate", delegate),
        ("inspect", inspect),
        ("verify", verify),
        ("respond", respond),
    ):
        wrapped = observed(name, node)
        # `destinations` передаётся только там, где узел маршрутизирует сам:
        # перегрузки `add_node` не принимают его пустым.
        if name in routes:
            builder.add_node(name, wrapped, destinations=routes[name])
        else:
            builder.add_node(name, wrapped)

    builder.add_edge(START, "observe")
    builder.add_edge("observe", "plan")
    builder.add_edge("plan", "reason")
    builder.add_edge("reason", "act")
    builder.add_edge("execute", "inspect")
    builder.add_edge("inspect", "verify")
    # Статических рёбер из `delegate` и `verify` нет: они маршрутизируют
    # `Command`, а ребро сработало бы вдобавок к решению узла, а не вместо него.
    builder.add_edge("respond", END)

    return builder.compile(checkpointer=checkpointer)
