"""Свежий снимок страницы: агент видит то, что сам же и поменял.

§4.2 требует прямо: «после каждой своей мутации он получает свежий снимок».
Пока снимок снимался один раз, в начале хода, агент работал по картине, которую
сам устарил. Дописанной ячейки в ней нет — и запись кода в неё отклонялась бы
как «такой ячейки не существует». Запущенная ячейка выглядела бы невыполненной —
и осмотр отказал бы «ядро пустое», глядя на живое ядро. На собственный прошлый
шаг сослаться было нельзя.

Свежесть приезжает квитанцией: снимок затронутого блока знает только та
сторона, которая его тронула. Сервер его не восстановит — у точечной правки
строки склеивает браузер, а результат запуска остаётся у него же.
"""

from typing import Any

from app.features.leo.commands import CommandOutcome
from app.features.leo.graph.nodes.delegate import _record
from app.features.leo.graph.state import LeoState, ToolRequest
from app.features.leo.page import (
    MAX_BLOCKS,
    BlockResult,
    LabBlockSnapshot,
    LabCellView,
    PageContext,
)
from app.features.leo.schemas import TraceStep
from app.shared.enums import Locale


def block(
    block_id: str = "b1",
    *,
    code: str = "старый код",
    cells: list[LabCellView] | None = None,
    result: BlockResult | None = None,
) -> LabBlockSnapshot:
    """Блок в том виде, в каком его видит агент."""
    return LabBlockSnapshot(
        id=block_id,
        kind="notebook",
        title="Блок",
        language="python",
        code=code,
        cells=cells or [],
        last_result=result,
    )


def page(*blocks: LabBlockSnapshot) -> PageContext:
    """Страница с этими блоками."""
    return PageContext(route="/lab", blocks=list(blocks), active_block_id=blocks[0].id)


def recorded(state: LeoState, receipt: CommandOutcome, tool: str = "write_code") -> dict[str, Any]:
    """Прогоняет запись исхода команды так, как это делает `delegate`."""
    return _record(
        state,
        0,
        ToolRequest(call_id="1", name=tool, arguments={"block_id": "b1"}),
        content="Выполнено",
        step=TraceStep(label=f"{tool}: готово", tool=tool),
        receipt=receipt,
        locale=Locale.RU,
    )


# --- Замена блока в снимке ---


def test_a_refreshed_block_replaces_the_stale_one() -> None:
    """Блок с тем же идентификатором заменяется, а не дублируется."""
    before = page(block(code="старый код"), block("b2"))

    after = before.refreshed(block(code="новый код"))

    assert [item.id for item in after.blocks] == ["b1", "b2"]
    assert after.block("b1") is not None
    assert after.block("b1").code == "новый код"  # type: ignore[union-attr]


def test_a_block_that_appeared_later_is_added() -> None:
    """Блок мог появиться после снимка — терять его незачем.

    Читатель вправе развернуть новый блок посреди хода, и агент мог тронуть
    именно его. Молча выбросить такой снимок значило бы забыть то, что уже
    произошло на странице.
    """
    after = page(block()).refreshed(block("b9", code="совсем новый"))

    assert [item.id for item in after.blocks] == ["b1", "b9"]


def test_the_page_does_not_grow_past_its_limit() -> None:
    """Предел на число блоков держится и при обновлении."""
    crowded = PageContext(
        route="/lab",
        blocks=[block(f"b{index}") for index in range(MAX_BLOCKS)],
    )

    after = crowded.refreshed(block("новый"))

    assert len(after.blocks) == MAX_BLOCKS
    assert after.block("новый") is not None


def test_refreshing_leaves_the_rest_of_the_page_alone() -> None:
    """Обновляется блок, а не страница: маршрут и статья остаются своими."""
    before = PageContext(route="/blog/stl", article_slug="stl", blocks=[block()])

    after = before.refreshed(block(code="иной"))

    assert (after.route, after.article_slug) == ("/blog/stl", "stl")


# --- Что видит агент после своей команды ---


def test_a_new_cell_is_visible_right_after_it_is_added() -> None:
    """Дописанная ячейка появляется в снимке сразу.

    Без этого следующая команда в неё же отклонялась бы здесь, на сервере:
    «ячейки нет» — при том, что она есть.
    """
    state = LeoState(page=page(block(cells=[LabCellView(id="c1", kind="code")])))
    fresh = block(cells=[LabCellView(id="c1", kind="code"), LabCellView(id="c2", kind="code")])

    update = recorded(state, CommandOutcome(ok=True, note="Добавил ячейку.", block=fresh))

    assert [cell.id for cell in update["page"].block("b1").cells] == ["c1", "c2"]


def test_an_executed_cell_stops_looking_untouched() -> None:
    """После запуска ячейка выглядит выполненной, а ядро — живым.

    По этому признаку осмотр решает, есть ли в ядре переменные. Со старым
    снимком он отказывал бы «ядро пустое», глядя на ядро, в котором только что
    посчитали.
    """
    state = LeoState(page=page(block(cells=[LabCellView(id="c1", kind="code")])))
    fresh = block(
        cells=[LabCellView(id="c1", kind="code", executed=True)],
        result=BlockResult(status="success"),
    )

    update = recorded(
        state, CommandOutcome(ok=True, note="статус success", block=fresh), "run_block"
    )

    refreshed = update["page"].block("b1")
    assert refreshed.cells[0].executed is True
    assert refreshed.last_result is not None


def test_a_receipt_without_a_snapshot_leaves_the_page_as_it_was() -> None:
    """Команда, не тронувшая блок, картину не меняет.

    Отказ без браузера, переход по маршруту, осмотр вывода — снимка у них нет,
    и подставлять вместо него пустоту было бы хуже, чем не трогать вовсе.
    """
    before = page(block(code="старый код"))
    update = recorded(LeoState(page=before), CommandOutcome(ok=True, note="перешёл"))

    assert update["page"] is before


def test_the_journal_still_remembers_what_was_there_before() -> None:
    """Журнал пишет «что было» по снимку до обновления, а не после.

    Обновление и запись в журнал идут в одном шаге, и перепутать их порядок —
    значит записать в «до» то же самое, что в «после».
    """
    state = LeoState(page=page(block(code="старый код")))
    receipt = CommandOutcome(
        ok=True, note="Записал.", code="новый код", block=block(code="новый код")
    )

    update = recorded(state, receipt)

    action = update["actions"][0]
    assert (action.before, action.after) == ("старый код", "новый код")
