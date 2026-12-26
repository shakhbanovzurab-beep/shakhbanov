"""Что граф отдаёт наружу: ход работы и итог обращения.

Типы живут здесь, а не в `agent.py`, по направлению зависимостей: события шлют
узлы, а фасад их только пересказывает. Обратный порядок — узел импортирует
фасад, фасад собирает граф — замкнул бы импорты в кольцо.

Форма не изменилась ни на поле. `router.py` разбирает те же `step`, `delta`,
`preview` и `outcome`, что и до графа, и знать о графе ему незачем.
"""

from dataclasses import dataclass, field
from typing import Any, Literal

from app.features.leo.blocks import Block
from app.features.leo.graph.state import ActionRecord
from app.features.leo.schemas import Citation, TraceStep


@dataclass(slots=True)
class AgentOutcome:
    """Итог одного обращения к агенту.

    `blocks` — то, что уходит фронтенду по контракту; `answer`, `citations`
    и `trace` остаются как удобные срезы для админки и логов.
    """

    answer: str
    blocks: list[Block] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    trace: list[TraceStep] = field(default_factory=list)
    # Что агент сделал в интерфейсе: уходит в журнал вместе с репликой.
    actions: list[ActionRecord] = field(default_factory=list)
    # Почему ход оборвался; пусто — дошёл до ответа сам.
    stop_reason: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    model: str | None = None
    latency_ms: int = 0


@dataclass(slots=True)
class AgentEvent:
    """Событие потока агента.

    `delta` — кусок текста ответа, он уходит читателю сразу; `preview` —
    дописанные блоки вместе с ещё не дописанным хвостом; `step` — что агент
    делает прямо сейчас; `command` — то, что должен выполнить интерфейс, после
    него поток останавливается до квитанции; `outcome` — итог, он приходит
    последним.
    """

    kind: Literal["step", "delta", "preview", "command", "outcome"]
    payload: dict[str, Any] = field(default_factory=dict)
    outcome: AgentOutcome | None = None


def step(text: str) -> AgentEvent:
    """Строка состояния: чем агент занят, пока читатель ждёт."""
    return AgentEvent(kind="step", payload={"text": text})


def delta(text: str) -> AgentEvent:
    """Очередной кусок текста ответа."""
    return AgentEvent(kind="delta", payload={"text": text})


def preview(blocks: list[Block], tail: str) -> AgentEvent:
    """Ответ в том виде, в каком он собран сейчас."""
    return AgentEvent(kind="preview", payload={"blocks": blocks, "tail": tail})


def command(request: dict[str, Any]) -> AgentEvent:
    """Команда интерфейсу. После неё поток замолкает и ждёт квитанции.

    Приходит из полезной нагрузки прерывания графа, а не пишется узлом в
    поток: узел при возобновлении выполняется заново, и написанное им ушло бы
    читателю дважды.
    """
    return AgentEvent(kind="command", payload=request)


def finished(outcome: AgentOutcome) -> AgentEvent:
    """Итог обращения. Приходит последним и ровно один раз."""
    return AgentEvent(kind="outcome", outcome=outcome)
