"""Сценарии Leo: окружение агента, признаки удачного хода и проигрывание сценария."""

from collections.abc import Callable
from dataclasses import dataclass, field

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.commands import CommandOutcome
from app.features.leo.completion import Completion
from app.features.leo.dialogue import build_dialogue_tools
from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.events import AgentOutcome
from app.features.leo.graph.runner import resume, run
from app.features.leo.hands import build_hand_tools
from app.features.leo.inspection import build_inspection_tools
from app.features.leo.models import Conversation
from app.features.leo.navigation import build_client_tools
from app.features.leo.page import LabBlockSnapshot, LabCellView, PageContext
from app.features.leo.perception import build_page_tools
from app.shared.enums import Locale
from tests.leo_fakes import ScriptedLLM
from tests.leo_harness import RecordingTool, context
from tests.test_leo_checkpoint import drain
from tests.test_leo_perception import page

HANDS = build_hand_tools(Locale.RU)
CLIENTS = {
    **build_client_tools(Locale.RU),
    **HANDS,
    **build_inspection_tools(Locale.RU),
    **build_dialogue_tools(Locale.RU),
}
PAGES = build_page_tools(Locale.RU)

PLAN = "Прочитать условие\nВписать решение\nЗапустить\nПроверить"


def ok(
    note: str = "готово",
    code: str | None = None,
    block: LabBlockSnapshot | None = None,
) -> CommandOutcome:
    """Квитанция об успешно выполненной команде.

    `block` — свежий снимок затронутого блока: его присылает браузер после
    каждой мутации, и без него агент действовал бы по картине, снятой в начале
    хода.
    """
    return CommandOutcome(ok=True, note=note, code=code, block=block)


def notebook_with(*cells: str) -> LabBlockSnapshot:
    """Ноутбук `b2` с названными ячейками — каким его вернёт браузер."""
    return LabBlockSnapshot(
        id="b2",
        kind="notebook",
        title="Разбор витрины",
        language="python",
        code="import pandas as pd",
        cells=[LabCellView(id=cell, kind="code", executed=False) for cell in cells],
    )


def exercise_page() -> PageContext:
    """Страница, где текущий блок — задание на SQL."""
    return page().model_copy(update={"active_block_id": "b1"})


@dataclass(frozen=True, slots=True)
class Scenario:
    """Одна история: что спросили, что отвечала модель, чего мы ждём."""

    name: str
    question: str
    turns: list[Completion]
    expect: Callable[[AgentOutcome], bool]
    why: str
    receipts: list[CommandOutcome] = field(default_factory=list)
    page: PageContext | None = None


def solved(outcome: AgentOutcome) -> bool:
    """Задание доведено до вердикта, и каждый шаг подтверждён."""
    tools = [step.tool for step in outcome.trace]
    return tools == ["write_code", "run_block", "check_exercise"] and outcome.stop_reason is None


def debugged(outcome: AgentOutcome) -> bool:
    """Упавший запуск не остановил работу: агент починил и дошёл до зачёта."""
    tools = [step.tool for step in outcome.trace]
    return tools.count("run_block") == 2 and tools[-1] == "check_exercise"


def edited_precisely(outcome: AgentOutcome) -> bool:
    """Ячейка правлена точечно, а не переписана целиком."""
    return [step.tool for step in outcome.trace] == ["edit_cell_range", "run_block"]


def wrote_into_its_own_cell(outcome: AgentOutcome) -> bool:
    """Агент дописал ячейку и вписал код именно в неё.

    Без свежего снимка вторая команда отклонилась бы на сервере — «такой
    ячейки нет», — потому что в снимке начала хода её действительно нет.
    """
    steps = [(step.tool, step.is_error) for step in outcome.trace]
    return steps == [("append_cell", False), ("write_code", False)]


def looked_before_writing(outcome: AgentOutcome) -> bool:
    """Данные осмотрены до того, как по ним написан код."""
    tools = [step.tool for step in outcome.trace]
    return "sample_rows" in tools and tools.index("sample_rows") < tools.index("write_code")


def asked_before_guessing(outcome: AgentOutcome) -> bool:
    """Развилка разрешена вопросом, а не догадкой, и работа продолжилась."""
    tools = [step.tool for step in outcome.trace]
    return tools[:1] == ["ask_user"] and "write_code" in tools


def answered_with_source(outcome: AgentOutcome) -> bool:
    """Ответ по материалам приходит со ссылкой на материал."""
    return bool(outcome.citations) and outcome.stop_reason is None


def explained_without_running(outcome: AgentOutcome) -> bool:
    """Отказ среды не превратился в перебор правок.

    Запуск был один: чинить в ответ на неподнятую песочницу нечего, и второй
    попытки быть не должно. Ход при этом доходит до ответа — читателю
    объясняют словами, а не бросают.
    """
    tools = [step.tool for step in outcome.trace]
    return tools.count("run_block") == 1 and outcome.stop_reason is None


def stopped_honestly(outcome: AgentOutcome) -> bool:
    """Остановился по пределу и не выдал непроверенное за сделанное."""
    return outcome.stop_reason is not None and "Остановился, не закончив" in outcome.answer


def pushed_back(outcome: AgentOutcome) -> bool:
    """Правка без запуска не прошла как готовый ответ."""
    return "run_block" in [step.tool for step in outcome.trace]


async def play(
    scenario: Scenario,
    session: AsyncSession,
    conversation: Conversation,
    saver: AsyncPostgresSaver,
) -> AgentOutcome | None:
    """Проигрывает сценарий целиком и возвращает итог.

    Ход агента прерывается на каждой команде и ждёт квитанции из браузера.
    Здесь браузера нет, и квитанции берутся из сценария по порядку — ровно так,
    как их прислал бы читатель, у которого всё получилось (или не получилось).
    """
    llm = ScriptedLLM(list(scenario.turns))
    tool = RecordingTool()

    def environment() -> LeoContext:
        return context(
            session,
            conversation,
            llm=llm,
            toolbox={"search_blog": tool},
            page_tools=PAGES,
            client_tools=CLIENTS,
        )

    events = await drain(
        run(conversation, scenario.question, environment(), saver, scenario.page),
    )
    for receipt in scenario.receipts:
        events = await drain(resume(conversation, receipt, environment(), saver))

    return next((event.outcome for event in reversed(events) if event.outcome), None)
