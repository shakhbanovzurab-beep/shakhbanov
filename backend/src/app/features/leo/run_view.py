"""Результат запуска блока кода из чата — в форме ответа блока.

Формы разные не случайно: у ноутбука вывод разложен по типам и рисуется
ячейкой, у чата — это один блок кода с текстом под ним. Таблицы переносятся
как есть — они у Leo уже умеют рисоваться; картинка из matplotlib едет как
есть, base64, и рисуется под выводом. Без неё блок кода в статье, где графики
строят на каждом шагу, показывал бы вместо графика отсылку в лабораторию.

Свои слова здесь — пометка вместо интерактивного графика и подпись под
обрезанной таблицей, — и обе на языке читателя.
"""

from typing import Final

from app.features.lab.outputs import ImageOutput, LabOutput, TableOutput
from app.features.lab.schemas import ExecutionResult
from app.features.leo import labels
from app.features.leo.blocks import ImageArtifact, RunArtifact, RunResponse, TableBlock
from app.features.leo.i18n import Phrase
from app.features.leo.language import shown
from app.shared.enums import Locale

# Как статус учебной среды называется в контракте сообщений. Отмена у чата не
# бывает: кнопки «Остановить» у блока нет.
_RUN_STATUS: Final[dict[str, str]] = {
    "success": "ok",
    "error": "error",
    "timeout": "timeout",
    "cancelled": "error",
}

INTERACTIVE = Phrase(
    "[интерактивный график: он рисуется в ноутбуке лаборатории]\n",
    "[interactive chart: it is drawn in the lab notebook]\n",
)


def as_run_response(result: ExecutionResult, locale: Locale) -> RunResponse:
    """Переводит результат учебной среды в ответ блока чата."""
    lines: list[str] = []
    artifacts: list[RunArtifact] = []
    for output in result.outputs:
        if output.type == "table":
            artifacts.append(_as_table(output, locale))
        elif isinstance(output, ImageOutput):
            artifacts.append(ImageArtifact(mime=output.mime, data=output.data))
        else:
            lines.append(_as_text(output, locale))
    return RunResponse(
        status=_RUN_STATUS[result.status],
        stdout="".join(lines),
        elapsed_ms=result.elapsed_ms,
        artifacts=artifacts,
    )


def _as_text(output: LabOutput, locale: Locale) -> str:
    """Строка, которой этот вывод выглядит в чате.

    Интерактивное — plotly, виджет — здесь становится пометкой: это чужой
    JavaScript, который ноутбук запирает в изолированную рамку, а у блока
    кода такой рамки нет. Притворяться и показывать его текстом хуже, чем
    честно отослать в лабораторию. Картинка сюда не доходит — она артефакт.
    """
    if output.type == "stream":
        return output.text
    if output.type == "value":
        return f"{output.text}\n"
    if output.type == "error":
        trace = "".join(f"{line}\n" for line in output.traceback)
        return f"{output.ename}: {output.evalue}\n{trace}"
    if output.type in {"html", "widget"}:
        return INTERACTIVE(locale)
    return ""


def _as_table(output: TableOutput, locale: Locale) -> TableBlock:
    """Таблица результата в виде блока чата."""
    note = output.note if output.note and shown(output.note, locale) else None
    return TableBlock(
        columns=[column.name for column in output.columns],
        rows=[[_scalar(cell) for cell in row] for row in output.rows],
        note=labels.rows(output.total_rows, locale) if output.truncated else note,
    ).truncated(locale)


def _scalar(cell: object) -> str | int | float | None:
    """Значение ячейки в том виде, в каком его принимает таблица Leo."""
    if cell is None or isinstance(cell, int | float | str):
        return cell
    return str(cell)
