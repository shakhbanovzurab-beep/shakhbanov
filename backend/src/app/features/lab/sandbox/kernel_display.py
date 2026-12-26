"""Показ значений: таблица, разметка, виджет, график или `repr`.

Сосед `worker.py` по каталогу и часть самого ядра: приложения не касается и
ничего из него не импортирует.
"""

import base64
import io
import sys
from typing import TYPE_CHECKING, Any, Final, cast

# Соседи по каталогу: ядро запускается файлом, и его каталог — первый в
# пути поиска. Проверке типов те же модули видны пакетом приложения —
# соседей по каталогу она не находит, а ветка `TYPE_CHECKING` исполняется
# только у неё.
if TYPE_CHECKING:
    from app.features.lab.sandbox import kernel_link as link
else:
    import kernel_link as link

# Потолки вывода. Ограничивать надо до сериализации: `print` в бесконечном
# цикле переполнит память раньше, чем кто-либо увидит первую строку.
MAX_TABLE_ROWS: Final = 500
MAX_VALUE_CHARS: Final = 20_000

# Пространство имён bokeh: его модели рисуют себя не так, как все.
BOKEH = "bokeh."

# Как виджет называет своё представление в наборе форматов.
WIDGET_MIME: Final = "application/vnd.jupyter.widget-view+json"


def _cell_value(value: object) -> str | int | float | bool | None:
    """Значение ячейки таблицы в том виде, в каком его ждёт контракт."""
    if value is None or isinstance(value, bool | int | float | str):
        return value
    item = getattr(value, "item", None)
    if callable(item):
        try:
            return _cell_value(item())
        except (ValueError, TypeError):
            pass
    isoformat = getattr(value, "isoformat", None)
    if callable(isoformat):
        return str(isoformat())
    return str(value)


def _spark_table(frame: Any) -> dict[str, Any] | None:
    """Превращает датафрейм Spark в таблицу контракта.

    Показывать `DataFrame[id: bigint]` вместо данных — ровно то, за что ругают
    учебные среды: читатель написал запрос и хочет увидеть строки. Забирается
    не весь набор, а первые несколько сотен строк: `toPandas()` целиком
    втягивает данные в память драйвера, и на большом наборе это верный способ
    убить сессию.
    """
    # Проверяется пространство имён, а не тип: импортировать pyspark ради
    # `isinstance` в ядре, где его может не быть, незачем. Имя модуля в
    # четвёртой версии — `pyspark.sql.classic.dataframe`, в третьей —
    # `pyspark.sql.dataframe`, поэтому сверяется префикс.
    if not type(frame).__module__.startswith("pyspark.sql") or not hasattr(frame, "toPandas"):
        return None
    head = frame.limit(MAX_TABLE_ROWS + 1).toPandas()
    table = _frame_table(head)
    if table is None:  # pragma: no cover — toPandas всегда даёт датафрейм
        return None
    extra = len(head) > MAX_TABLE_ROWS
    return {
        **table,
        "rows": table["rows"][:MAX_TABLE_ROWS],
        # Полное число строк не считается: `count()` — это отдельный проход по
        # всем данным, и платить им за каждый показ таблицы нельзя.
        "total_rows": MAX_TABLE_ROWS if extra else len(head),
        "truncated": extra,
        "note": f"первые {MAX_TABLE_ROWS} строк" if extra else None,
    }


def _frame_table(frame: Any) -> dict[str, Any] | None:
    """Превращает `DataFrame` в таблицу контракта.

    Проверяется не тип, а форма: импортировать pandas ради `isinstance` в
    ядре, которому его могли и не поставить, незачем.
    """
    columns = getattr(frame, "columns", None)
    dtypes = getattr(frame, "dtypes", None)
    if columns is None or dtypes is None or not hasattr(frame, "head"):
        return None

    import pandas as pd  # noqa: PLC0415 — pandas есть только там, где есть датафрейм

    if not isinstance(frame, pd.DataFrame):
        return None

    total = len(frame)
    head = frame.head(MAX_TABLE_ROWS)
    return {
        "kind": "table",
        "columns": [{"name": str(name), "type": str(frame.dtypes[name])} for name in frame.columns],
        "rows": [
            [_cell_value(None if pd.isna(value) else value) for value in row]
            for row in head.itertuples(index=False, name=None)
        ],
        "total_rows": total,
        "truncated": total > MAX_TABLE_ROWS,
        "note": None,
    }


def _table_of(value: object) -> dict[str, Any] | None:
    """Таблица из значения, каким бы датафреймом оно ни было."""
    return _frame_table(value) or _spark_table(value)


def _html_of(value: object) -> str | None:
    """Разметка объекта, если он умеет рисовать себя сам.

    Порядок важен. `_repr_html_` есть и у `DataFrame`, но таблицу лучше
    показать настоящей таблицей: она прокручивается и читается как данные, а
    не как картинка из HTML. Поэтому датафрейм разбирается раньше, а сюда
    попадает остальное — plotly, `Styler`, `IPython.display.HTML`.

    Bokeh выделен отдельно: `_repr_html_` у его моделей нет, разметку собирает
    `file_html`. Без этой ветки читатель видел бы `figure(id='p1002', ...)`
    вместо графика.
    """
    module = type(value).__module__ or ""
    if module.startswith(BOKEH):
        try:
            from bokeh.embed import file_html  # noqa: PLC0415
            from bokeh.resources import CDN  # noqa: PLC0415

            # Модель bokeh здесь — `object`: тип известен только по имени
            # пространства имён, проверить его иначе нечем.
            return str(file_html(cast("Any", value), CDN, "график"))
        except Exception:  # noqa: BLE001 — не нарисовалось, покажем значением
            return None

    render = getattr(value, "_repr_html_", None)
    if not callable(render):
        return None
    try:
        markup = render()
    except Exception:  # noqa: BLE001 — сломанный repr не должен ронять ячейку
        return None
    return str(markup) if markup else None


def present(value: object, count: int | None) -> None:
    """Показывает значение так, как его лучше читать.

    Порядок проб не случаен: виджет — модель, а не разметка; датафрейм лучше
    настоящей таблицей, чем картинкой из HTML; всё остальное, что умеет
    рисовать себя само, — разметкой. И только в конце — `repr`.
    """
    model = _widget_view(value)
    if model is not None:
        link.emit({"kind": "widget", "model_id": model})
        return
    table = _table_of(value)
    if table is not None:
        link.emit(table)
        return
    markup = _html_of(value)
    if markup is not None:
        link.emit({"kind": "html", "html": markup})
        return
    link.emit({"kind": "value", "text": repr(value)[:MAX_VALUE_CHARS], "count": count})


def show(value: object) -> None:
    """Показывает объект — то же, что `display` в Jupyter.

    Нужен для того же, для чего он есть в ноутбуке: показать несколько
    графиков из одной ячейки или что-то из середины цикла. Значение
    последнего выражения показывается и без него, но оно одно на ячейку.
    """
    sys.stdout.flush()
    present(value, None)


def figures() -> list[dict[str, Any]]:
    """Снимает нарисованные графики и закрывает их.

    Закрывать обязательно: незакрытая фигура остаётся в глобальном реестре
    matplotlib и приезжает второй раз вместе со следующей ячейкой.
    """
    if "matplotlib.pyplot" not in sys.modules:
        return []
    pyplot = sys.modules["matplotlib.pyplot"]
    images: list[dict[str, Any]] = []
    for number in list(pyplot.get_fignums()):
        figure = pyplot.figure(number)
        buffer = io.BytesIO()
        figure.savefig(buffer, format="png", dpi=110, bbox_inches="tight")
        images.append(
            {
                "kind": "image",
                "mime": "image/png",
                "data": base64.b64encode(buffer.getvalue()).decode("ascii"),
            },
        )
        pyplot.close(figure)
    return images


def _widget_view(value: object) -> str | None:
    """Идентификатор модели, если объект — виджет.

    Проверяется не тип, а протокол: у виджета есть `_repr_mimebundle_`, и в
    нём лежит ссылка на модель. Так же его узнаёт и настоящий Jupyter.
    """
    bundle = getattr(value, "_repr_mimebundle_", None)
    if not callable(bundle):
        return None
    try:
        data = bundle()
    except Exception:  # noqa: BLE001 — сломанный виджет не должен ронять ячейку
        return None
    if isinstance(data, tuple):
        data = data[0]
    if not isinstance(data, dict):
        return None
    view = data.get(WIDGET_MIME)
    if not isinstance(view, dict):
        return None
    model = view.get("model_id")
    return str(model) if model else None
