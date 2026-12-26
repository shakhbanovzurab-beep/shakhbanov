"""Вывод ячейки: потоки, значения, таблицы, картинки, разметка, виджеты, ввод и блоки Leo.

Форма повторяет модель Jupyter (`stream`, `execute_result`, `display_data`,
`error`) и контракт `frontend/src/features/lab/types.ts`: та же форма ложится и
на SQL, и на Spark, и второй реализации таблиц, картинок и трейсбеков не
требует.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.features.leo.blocks import Block

# Значение ячейки. `bool` стоит перед `int` намеренно: в Python `bool` — подтип
# `int`, и обратный порядок отдал бы наружу 1 вместо true.
CellValue = bool | int | float | str | None


class TableColumn(BaseModel):
    """Колонка результата: имя и тип из курсора или схемы датафрейма."""

    name: str
    type: str | None = None


class TableOutput(BaseModel):
    """Табличный вывод: результат SQL, `df.show()` или `DataFrame`.

    `total_rows` отличается от длины `rows`, когда выдача обрезана: учебный
    запрос легко возвращает миллионы строк, и таблица показывает первые,
    честно сообщая об остальных.
    """

    type: Literal["table"] = "table"
    columns: list[TableColumn]
    rows: list[list[CellValue]]
    total_rows: int
    truncated: bool = False
    note: str | None = None


class StreamOutput(BaseModel):
    """Поток stdout/stderr. Дописывается кусками, поэтому отдельный тип."""

    type: Literal["stream"] = "stream"
    name: Literal["stdout", "stderr"]
    text: str


class ValueOutput(BaseModel):
    """Значение последнего выражения ячейки — как `Out[3]` в ноутбуке."""

    type: Literal["value"] = "value"
    text: str
    execution_count: int | None = None


class ErrorOutput(BaseModel):
    """Ошибка исполнения с разобранным трейсбеком: строки красятся по одной.

    `ename` обязан совпадать с настоящим именем ошибки — `NameError`,
    `ZeroDivisionError`, `AnalysisException`: читатель ищет причину теми же
    словами, какими её называет язык.
    """

    type: Literal["error"] = "error"
    ename: str
    evalue: str
    traceback: list[str] = Field(default_factory=list)


class ImageOutput(BaseModel):
    """Картинка из matplotlib: base64 без префикса `data:`."""

    type: Literal["image"] = "image"
    mime: Literal["image/png", "image/svg+xml"] = "image/png"
    data: str


class HtmlOutput(BaseModel):
    """Интерактивная визуализация: plotly, bokeh, `Styler` из pandas.

    Приезжает готовой разметкой, потому что рисует её сама библиотека — своим
    JavaScript, своими размерами, своим взаимодействием. Отрисовать это
    иначе, чем показав как есть, нельзя: перерисовывать plotly своими руками
    значило бы писать второй plotly.

    Разметка сюда попадает от кода читателя, то есть она недоверенная. На
    стороне интерфейса она открывается в изолированном фрейме без доступа к
    странице — иначе `_repr_html_` был бы прямым путём к чужим cookie.
    """

    type: Literal["html"] = "html"
    html: str
    # Высота в пикселях, если библиотека её назвала. Иначе фрейм меряет себя
    # сам и сообщает размер наружу.
    height: int | None = None


class WidgetOutput(BaseModel):
    """Место виджета в выводе ячейки.

    Сам виджет здесь не едет: он живёт моделью в ядре, а в браузере — её
    отражением, собранным из сообщений канала (`comm`). Этот вывод говорит
    только одно: сюда, в это место вывода, нужно поставить представление
    модели с таким идентификатором.
    """

    type: Literal["widget"] = "widget"
    model_id: str


class CommOutput(BaseModel):
    """Сообщение канала виджета: из ядра в браузер.

    Не вывод в привычном смысле — рисовать его нечем и незачем. Едет вместе с
    выводом потому, что порядок важен: модель обязана появиться раньше места,
    где её показывают, а обновление — после того, что его вызвало.

    `comm_open` несёт полное состояние модели, `comm_msg` — изменения,
    `comm_close` — конец её жизни.
    """

    type: Literal["comm"] = "comm"
    msg_type: str
    comm_id: str
    target_name: str
    data: dict[str, Any]
    # Служебные данные сообщения. В них едет версия протокола виджетов, без
    # которой сторона браузера отказывается принимать модель.
    metadata: dict[str, Any] = Field(default_factory=dict)
    # Двоичные части сообщения в base64: их шлют виджеты с изображениями и
    # массивами, а JSON двоичного не носит.
    buffers: list[str] = Field(default_factory=list)


class InputOutput(BaseModel):
    """Ячейка ждёт ввода с клавиатуры.

    Приходит потоком в тот момент, когда код читателя дошёл до `input()`, и
    означает ровно одно: счёт остановлен, пока не придёт ответ. Ответ едет
    обратно отдельным запросом (`InputRequest`) — как у виджетов, и по той же
    причине: канал вывода односторонний.

    В сохранённом результате ячейки этого вывода нет, как нет там и ответа:
    набранное видно в поле ввода, пока ячейка считается, а печатать его ещё и
    в вывод значило бы показывать `a = input()` с `print(a)` дважды подряд.
    """

    type: Literal["input"] = "input"
    prompt: str = ""


class BlockOutput(BaseModel):
    """Готовый блок ответа Leo, переиспользованный как артефакт запуска.

    График, формула и цитата уже умеют рисоваться в панели Leo — второй
    реализации тех же блоков в лаборатории быть не должно.
    """

    type: Literal["block"] = "block"
    block: Block


LabOutput = Annotated[
    TableOutput
    | StreamOutput
    | ValueOutput
    | ErrorOutput
    | ImageOutput
    | HtmlOutput
    | WidgetOutput
    | CommOutput
    | InputOutput
    | BlockOutput,
    Field(discriminator="type"),
]
