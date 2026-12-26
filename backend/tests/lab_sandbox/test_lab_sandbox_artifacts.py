"""Ядро песочницы: артефакты — таблицы, графики, разметка."""

from app.features.lab.outputs import HtmlOutput, ImageOutput, TableOutput
from app.features.lab.sandbox.agent import Agent
from tests.lab_sandbox.sandbox_runs import only, run


async def test_dataframe_becomes_a_table(kernel: Agent) -> None:
    result = await run(
        kernel,
        "import pandas as pd\npd.DataFrame({'товар': ['а', 'б'], 'цена': [10, 20]})",
    )

    table = only(result, TableOutput)
    assert [column.name for column in table.columns] == ["товар", "цена"]
    assert table.rows == [["а", 10], ["б", 20]]


async def test_wide_dataframe_is_truncated(kernel: Agent) -> None:
    result = await run(kernel, "import pandas as pd\npd.DataFrame({'n': range(5000)})")

    table = only(result, TableOutput)
    assert table.truncated
    assert table.total_rows == 5000


async def test_plot_becomes_an_image(kernel: Agent) -> None:
    result = await run(kernel, "import matplotlib.pyplot as plt\nplt.plot([1, 2, 3])\nNone")

    assert only(result, ImageOutput).mime == "image/png"


async def test_figures_do_not_leak_into_the_next_cell(kernel: Agent) -> None:
    await run(kernel, "import matplotlib.pyplot as plt\nplt.plot([1, 2])\nNone")
    result = await run(kernel, "print('без графика')")

    assert [o for o in result.outputs if isinstance(o, ImageOutput)] == []


async def test_plotly_show_becomes_markup(kernel: Agent) -> None:
    """`fig.show()` показывает график, а не открывает браузер.

    Без перехвата plotly выбирает средство вывода `browser`, зовёт
    `webbrowser.open`, ничего не находит и молчит: ячейка отрабатывала без
    ошибок и без единого вывода.
    """
    result = await run(
        kernel,
        "import plotly.graph_objects as go\n"
        "fig = go.Figure(data=[go.Bar(x=[1, 2], y=[3, 4])])\n"
        "fig.show()",
    )

    assert "cdn.plot.ly" in only(result, HtmlOutput).html


async def test_bokeh_show_becomes_markup(kernel: Agent) -> None:
    """`show(p)` из bokeh — то же самое: без перехвата пишет файл на диск."""
    result = await run(
        kernel,
        "from bokeh.plotting import figure, show\n"
        "p = figure(width=400, height=300)\n"
        "p.line([1, 2, 3], [1, 4, 9])\n"
        "show(p)",
    )

    assert "bokeh" in only(result, HtmlOutput).html.lower()


async def test_bokeh_output_notebook_does_not_fail(kernel: Agent) -> None:
    """`output_notebook()` стоит первой строкой в каждом втором примере.

    Настоящий грузит bokeh.js через ядро IPython, которого здесь нет. Ошибка
    на этой строке означала бы, что до графика читатель не дошёл вовсе.
    """
    result = await run(
        kernel,
        "from bokeh.io import output_notebook, show\n"
        "from bokeh.plotting import figure\n"
        "output_notebook()\n"
        "p = figure(width=400, height=300)\n"
        "p.line([1, 2], [3, 4])\n"
        "show(p)",
    )

    assert result.status == "success"
    assert "bokeh" in only(result, HtmlOutput).html.lower()
