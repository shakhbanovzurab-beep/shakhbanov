"""Состояние графа Leo.

Состояние типизировано и целиком сериализуемо: оно ложится в чекпоинт после
каждого шага, и вернуться к нему должна любая реплика API, а не та, что его
завела. Поэтому здесь нет ни сессии базы, ни клиента модели, ни инструментов —
всё это живёт в `LeoContext` и в чекпоинт не попадает.

Редьюсеров на списках намеренно нет. `observe` начинает ход заново — стирает
трассу и цитаты прошлого вопроса, — а `operator.add` умеет только дописывать:
с ним первый же второй вопрос в диалоге получил бы следы предыдущего. Узлы
дописывают явно, `state.trace + [шаг]`, и одновременных писателей у этих полей
нет: инструменты одного хода исполняются внутри одного узла.
"""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.features.leo.page import PageContext
from app.features.leo.schemas import Citation, TraceStep

# Почему граф остановился. Пусто — дошёл до ответа сам. Каждая причина
# названа отдельно: «кончился бюджет» не говорит ни читателю, ни разбирающему,
# что именно пошло не так.
StopReason = Literal[
    "step_budget",
    "run_budget",
    "debug_budget",
    "debug_on_step",
    "circling",
    "plan_stalled",
    "failure_streak",
    "token_budget",
    "cost_budget",
    "time_budget",
    "repeat",
    "no_completion",
    "cancelled",
    "environment",
]

PlanStatus = Literal["pending", "active", "done", "failed"]

# Чем был вызов по сути. По этому разбору `verify` понимает, есть ли
# доказательство сделанного: у запуска это статус, у проверки — вердикт, у
# чтения — сам факт ответа.
ObservationKind = Literal["run", "check", "edit", "read", "move", "other"]


class ToolRequest(BaseModel):
    """Вызов инструмента, о котором попросила модель.

    Отдельный тип, а не `ToolInvocation` из `llm.py`: тот описывает ответ
    провайдера и живёт ровно один ход, а этот переживает перезапуск API в
    чекпоинте и потому обязан быть моделью Pydantic.
    """

    call_id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class PlanStep(BaseModel):
    """Шаг плана — артефакт состояния, а не мысль в тексте ответа.

    План показывается читателю и переигрывается при новых фактах. Молчащая
    панель на долгой задаче читается как обрыв связи.
    """

    id: int
    text: str
    status: PlanStatus = "pending"


class Observation(BaseModel):
    """Что инструмент вернул на самом деле.

    Не «модель считает, что получилось», а что пришло: статус запуска, класс
    ошибки, вердикт проверки. Единственное основание, по которому `verify`
    вправе объявить шаг выполненным.
    """

    tool: str
    ok: bool
    kind: ObservationKind
    detail: str = ""
    # Помешала среда, а не код: песочница не поднята, набор данных не
    # подключён, квота занята. Разница не формальная — чинить свой код в ответ
    # на неподнятую песочницу бессмысленно и дорого.
    blocked: bool = False


class ActionRecord(BaseModel):
    """Действие агента в интерфейсе — то, что попадёт в журнал.

    Копится в состоянии и сохраняется вместе с репликой: писать в базу посреди
    хода значило бы коммитить его наполовину, а ход может остановиться на
    команде и не дойти до ответа.
    """

    action: str
    block_id: str | None = None
    ok: bool = True
    note: str = ""
    before: str | None = None
    after: str | None = None


class Attempt(BaseModel):
    """Попытка решить: отпечаток кода и чем она кончилась.

    Хранится, чтобы не повторять неудавшееся. Тот же код в том же блоке даст
    тот же результат, и вторая попытка — это не упорство, а зацикливание.
    """

    code_hash: str
    block_id: str
    ok: bool


class LeoState(BaseModel):
    """Ход работы над одним вопросом читателя."""

    question: str = ""

    # Что открыто у читателя. Снимок приходит с каждым вопросом и заменяется
    # целиком: между репликами страница могла измениться вся.
    page: PageContext | None = None

    # Диалог в формате провайдера: системный промпт, история, вопрос, ходы
    # модели и результаты инструментов.
    messages: list[dict[str, Any]] = Field(default_factory=list)

    # Инструменты, которые модель попросила на текущем шаге и которые ещё не
    # исполнены. Пусто — модель ответила словами.
    pending: list[ToolRequest] = Field(default_factory=list)

    # План и его исполнение.
    plan: list[PlanStep] = Field(default_factory=list)
    replans: int = 0

    # Разбор фактических результатов и история попыток.
    observations: list[Observation] = Field(default_factory=list)
    attempts: list[Attempt] = Field(default_factory=list)
    # Что агент сделал в интерфейсе: журнал уходит в базу вместе с репликой.
    actions: list[ActionRecord] = Field(default_factory=list)

    trace: list[TraceStep] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)

    # Ходов модели за этот вопрос. По нему считается потолок: столько же
    # итераций делал прежний цикл.
    steps: int = 0
    # Запусков кода: они стоят процессорных секунд читателя, а не токенов.
    runs: int = 0
    # Итераций дебага — на задачу целиком и на текущий шаг плана.
    debug_rounds: int = 0
    debug_on_step: int = 0
    # Гипотеза о причине последней ошибки — словами модели. §7 требует, чтобы
    # она попадала в состояние и в трассу: непроверенная гипотеза — это то,
    # что агент обязан назвать, когда останавливается, не починив.
    hypothesis: str = ""
    # На каком ходу план в последний раз сдвинулся. По этой отметке видно, что
    # он стоит: сам по себе номер шага о движении ничего не говорит.
    plan_moved_at: int = 0
    # С какого действия считать круги. Переигранный план обнуляет счёт:
    # прошлые метания были про прошлый план, и вменять их новому незачем.
    circle_from: int = 0
    # Неуспешных шагов подряд. Обнуляется первым удавшимся.
    failures_in_row: int = 0
    # Сколько раз среда отказала. Первый раз — повод объяснить и работать без
    # запуска; второй — повод остановиться: ждать, что она поднимется сама
    # посреди хода, незачем.
    blocked_runs: int = 0
    # Про сколько отказов модели уже сказано. Без этой отметки указание
    # повторялось бы на каждом заходе в узел: наблюдение об отказе никуда не
    # девается, и ход крутился бы вокруг него до исчерпания бюджета.
    blocked_told: int = 0
    # Отпечатки вызовов прошлого шага: по ним ловится повтор.
    last_calls: list[str] = Field(default_factory=list)
    # Сколько шагов трассы уже разобрано в наблюдения: по этой отметке узел
    # `inspect` находит то, что произошло на последнем шаге.
    inspected: int = 0
    # Модель считает, что готова отвечать. Проверяется, есть ли чем.
    answering: bool = False
    # Сколько раз `verify` уже возвращал модель доделывать. Один раз — помощь,
    # каждый раз — спор с моделью вместо ответа читателю.
    pushbacks: int = 0
    # Сколько раз ответ возвращали переписать на языке сайта. Один раз —
    # поправка; второй ответ не на том языке заменяется отказом, а не
    # третьей попыткой: спор с моделью о языке читателю не нужен.
    relanguaged: int = 0

    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    model: str | None = None

    answer: str = ""
    stop_reason: StopReason | None = None


def fresh(question: str, page: PageContext | None = None) -> dict[str, Any]:
    """Состояние в начале нового вопроса.

    Возвращается словарём, а не моделью: граф принимает на вход частичное
    обновление, и перечислить поля явно надёжнее, чем полагаться на то, что у
    модели все значения по умолчанию совпадают с началом хода.
    """
    return {
        "question": question,
        "page": page,
        "messages": [],
        "pending": [],
        "plan": [],
        "replans": 0,
        "observations": [],
        "attempts": [],
        "actions": [],
        "trace": [],
        "citations": [],
        "steps": 0,
        "runs": 0,
        "debug_rounds": 0,
        "debug_on_step": 0,
        "hypothesis": "",
        "plan_moved_at": 0,
        "circle_from": 0,
        "failures_in_row": 0,
        "blocked_runs": 0,
        "blocked_told": 0,
        "last_calls": [],
        "inspected": 0,
        "answering": False,
        "pushbacks": 0,
        "relanguaged": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "cost_usd": 0.0,
        "model": None,
        "answer": "",
        "stop_reason": None,
    }
