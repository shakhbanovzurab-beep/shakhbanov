"""Библиотеки, которые показывают график сами.

`fig.show()` в plotly и `show(p)` в bokeh рассчитаны на две обстановки:
ноутбук с живым ядром IPython и рабочий стол с браузером. В песочнице нет ни
той, ни другой. Plotly выбирает средство вывода `browser` и зовёт
`webbrowser.open`; bokeh пишет разметку во временный файл и делает то же
самое. В контейнере без браузера обе попытки заканчиваются ничем — и
заканчиваются молча, не бросив ни исключения, ни строчки в поток ошибок.
Читатель видел «запустите код — здесь появится результат» под ячейкой,
которая отработала целиком и без единой ошибки.

Поэтому `show` уводится на показ ядра. Разметку обеих библиотек ядро и так
умеет брать — ею рисуется фигура, оставленная последним выражением ячейки, — и
`show` становится тем, чем он и является в ноутбуке: ещё одним способом
показать то же самое, посреди ячейки и сколько угодно раз.

Отдельным файлом, а не куском ядра: знание здесь цельное и постороннее — про
чужие библиотеки, а не про исполнение кода. Наружу торчит одна `install`,
внутрь приходит один способ показать значение и один — отправить готовую
разметку; ни о протоколе ядра, ни о его выводе модуль не знает ничего.
"""

import builtins
import contextlib
import sys
from collections.abc import Callable
from types import ModuleType
from typing import Any, Final, cast

# Показать значение так, как ядро показывает результат ячейки.
type Show = Callable[[object], None]

# Отправить готовый кусок вывода.
type Emit = Callable[[dict[str, Any]], None]


def _unshown(_value: object) -> None:
    """Показ до подключения: сам по себе модуль не показывает ничего."""


def _unsent(_message: dict[str, Any]) -> None:
    """Отправка до подключения: канала у модуля своего нет."""


_show: Show = _unshown
_emit: Emit = _unsent


def _show_plotly() -> None:
    """Уводит показ plotly на наш."""
    import plotly.io as pio  # noqa: PLC0415 — библиотека появилась только что

    def show(figure: object, *_args: object, **_keys: object) -> None:
        # Фигурой plotly считает и обычный словарь. `_repr_html_` у него нет,
        # и разметку для него собирает сама библиотека.
        if isinstance(figure, dict):
            # Печать выталкивается первой: у графика своё место в выводе, и
            # встать раньше напечатанной перед ним строки он не должен.
            sys.stdout.flush()
            markup = pio.to_html(figure, include_plotlyjs="cdn", full_html=False)
            _emit({"kind": "html", "html": str(markup)})
            return
        _show(figure)

    pio.show = cast("Any", show)

    # Способ из старых учебников: `plotly.offline.iplot(fig)`. Ведёт себя так
    # же — ищет ноутбук, не находит и пишет файл на диск.
    with contextlib.suppress(ImportError):
        from plotly import offline  # noqa: PLC0415

        offline.iplot = cast("Any", show)
        offline.plot = cast("Any", show)


def _show_bokeh() -> None:
    """Уводит показ bokeh на наш."""
    import bokeh.io  # noqa: PLC0415 — библиотека появилась только что
    import bokeh.plotting  # noqa: PLC0415

    def show(obj: object, *_args: object, **_keys: object) -> None:
        _show(obj)

    def nothing(*_args: object, **_keys: object) -> None:
        """`output_notebook` без ноутбука.

        Настоящий грузит bokeh.js через ядро IPython, которого здесь нет.
        Делать ему нечего, но и падать не за что: строка `output_notebook()`
        стоит первой в каждом втором примере, и ошибка на ней означала бы, что
        до графика читатель не дошёл вовсе.
        """

    # Оба имени — разные ссылки на одну функцию, и читатель берёт то из них,
    # какое подсказал ему пример: `from bokeh.io import show` и
    # `from bokeh.plotting import show` встречаются одинаково часто.
    bokeh.io.show = cast("Any", show)
    bokeh.plotting.show = cast("Any", show)
    bokeh.io.output_notebook = cast("Any", nothing)
    bokeh.plotting.output_notebook = cast("Any", nothing)


# Что чинится при появлении библиотеки. Ключ — имя верхнего уровня.
_PATCHES: Final = {"plotly": _show_plotly, "bokeh": _show_bokeh}

# Уже починенное: правка делается один раз на процесс.
_patched: set[str] = set()


def _repair() -> None:
    """Чинит показ у всех библиотек, которые уже появились в процессе."""
    for root, patch in _PATCHES.items():
        if root in _patched or root not in sys.modules:
            continue
        # Отметка ставится до попытки: правка, которая не удалась, не должна
        # повторяться на каждом следующем импорте.
        _patched.add(root)
        with contextlib.suppress(Exception):
            patch()


def install(show: Show, emit: Emit) -> None:
    """Ставит перехват импорта: библиотека чинится, как только появится.

    Заранее — никак. Ни plotly, ни bokeh не грузятся вместе с ядром: обе
    тяжёлые, а нужны далеко не каждой ячейке. Починить их можно только после
    того, как их импортировал сам читатель, а своего события у импорта нет —
    поэтому перехватывается он сам.

    Считается глубина, и правка делается только на выходе из самого внешнего
    импорта. Иначе она приходится на середину чужой инициализации: пакет
    грузит свои части сам, обёртка срабатывает на первой из них — и `bokeh.io`
    к этому мгновению есть, а `bokeh.plotting` ещё нет. Правка тихо падала,
    второй попытки не полагалось, и `show` оставался прежним.
    """
    global _show, _emit  # noqa: PLW0603 — единственный показ на процесс
    _show = show
    _emit = emit

    original = builtins.__import__
    depth = 0

    def hooked(name: str, *args: object, **keys: object) -> ModuleType:
        nonlocal depth
        depth += 1
        try:
            module = original(name, *args, **keys)  # type: ignore[arg-type]
        finally:
            depth -= 1
        if depth == 0:
            _repair()
        return module

    builtins.__import__ = cast("Any", hooked)

    # Библиотека могла оказаться в процессе и раньше перехвата.
    _repair()
