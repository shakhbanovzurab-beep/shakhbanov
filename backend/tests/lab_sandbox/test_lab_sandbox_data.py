"""Ядро песочницы: данные — `%%sql`, `lab.put`, `lab.get`."""

from base64 import b64encode

from app.features.lab import frames
from app.features.lab.outputs import ErrorOutput, StreamOutput
from app.features.lab.sandbox.agent import Agent
from app.features.lab.sandbox.orders import BindOrder
from tests.lab_sandbox.sandbox_runs import only, run


async def test_sql_result_becomes_a_variable(kernel: Agent) -> None:
    """Результат запроса приезжает готовым: ходить за ним песочнице некуда."""
    payload = frames.encode(["клиент", "заказы"], [[1, 3], [2, 5]])

    bound = await kernel.bind(
        BindOrder(name="rfm", arrow=b64encode(payload).decode(), timeout_ms=30_000),
    )
    seen = await run(kernel, "print(list(rfm['клиент']), int(rfm['заказы'].sum()))")

    assert bound.status == "success"
    assert only(seen, StreamOutput).text.strip() == "[1, 2] 8"


async def test_put_and_get_carry_a_frame_between_sessions(kernel: Agent) -> None:
    """`lab.put` и `lab.get` — это файл на общем томе читателя.

    Здесь проверяется сам круг: положили в одной сессии, прочли в другой.
    Вторая сессия в тесте — то же ядро после сброса состояния: том общий, а
    переменные нет.
    """
    await run(kernel, "import pandas as pd\nlab.put('чек', pd.DataFrame({'сумма': [10, 20]}))")
    seen = await run(
        kernel,
        "print(lab.names(), int(lab.get('чек')['сумма'].sum()))",
        keep_state=False,
    )

    assert only(seen, StreamOutput).text.strip() == "['чек'] 30"


async def test_names_outside_the_alphabet_are_refused(kernel: Agent) -> None:
    """Имя результата — это имя файла: «../» из ячейки наружу не выйдет."""
    seen = await run(kernel, "lab.put('../побег', 1)")

    assert only(seen, ErrorOutput).ename == "ValueError"


async def test_sessions_share_a_kernel_but_not_variables(kernel: Agent) -> None:
    """Блоки страницы — сессии одного ядра, а не контейнеры на каждый.

    Контейнер на блок означал бы сотню мегабайт на открытую вкладку: у
    страницы лаборатории их десяток. Ядро одно, области видимости раздельные —
    переменная ноутбука не должна доставаться заданию.
    """
    await run(kernel, "секрет = 'ноутбук'", session="notebook")
    mine = await run(kernel, "print(секрет)", session="notebook")
    theirs = await run(kernel, "print(секрет)", session="exercise")

    assert only(mine, StreamOutput).text.strip() == "ноутбук"
    assert only(theirs, ErrorOutput).ename == "NameError"


async def test_each_session_counts_its_own_cells(kernel: Agent) -> None:
    """`In [7]` — номер ячейки этого блока, а не всех блоков страницы."""
    await run(kernel, "1", session="notebook")
    await run(kernel, "2", session="notebook")
    first_of_other = await run(kernel, "3", session="console")

    assert first_of_other.execution_count == 1
