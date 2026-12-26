"""Ядро песочницы: виджеты.

Виджет живёт в двух местах: модель в ядре и её отражение в браузере. Здесь
проверяется половина, за которую отвечает ядро, — что модель объявляется
каналом, что место для неё называется в выводе и что сообщение из браузера
доходит до обработчика читателя.
"""

import pytest

from app.features.lab.outputs import CommOutput, WidgetOutput
from app.features.lab.sandbox.agent import Agent
from app.features.lab.sandbox.orders import CommOrder
from app.features.lab.sandbox.protocol import KernelGoneError
from tests.lab_sandbox.sandbox_runs import only, printed, run

SLIDER = """
import ipywidgets as w
слайдер = w.IntSlider(value=3, min=0, max=10)
слайдер.observe(lambda change: print("стало", change["new"]), names="value")
слайдер
"""


async def test_widget_announces_its_model(kernel: Agent) -> None:
    result = await run(kernel, SLIDER)

    opened = [o for o in result.outputs if isinstance(o, CommOutput)]
    view = only(result, WidgetOutput)
    assert result.status == "success"
    assert [o.msg_type for o in opened] == ["comm_open"] * len(opened)
    assert opened, "модель виджета не объявлена каналом"
    # Место в выводе указывает на одну из объявленных моделей — иначе браузеру
    # нечего показывать.
    assert view.model_id in {o.comm_id for o in opened}


async def test_widget_state_carries_the_protocol_version(kernel: Agent) -> None:
    """Без версии протокола браузер отказывается принимать модель."""
    result = await run(kernel, SLIDER)

    opened = [o for o in result.outputs if isinstance(o, CommOutput)]
    assert all(o.metadata.get("version") for o in opened)


async def test_message_from_the_browser_reaches_the_handler(kernel: Agent) -> None:
    """Ползунок двигают в браузере — обработчик срабатывает в Python."""
    result = await run(kernel, SLIDER)
    model = only(result, WidgetOutput).model_id

    answer = await kernel.deliver(
        CommOrder(
            comm_id=model,
            data={"method": "update", "state": {"value": 9}, "buffer_paths": []},
            timeout_ms=10_000,
        ),
    )

    assert "стало 9" in printed(answer)
    # Ответ модели уходит обратно в браузер тем же каналом.
    assert any(isinstance(o, CommOutput) for o in answer.outputs)


async def test_widget_message_does_not_count_as_a_cell(kernel: Agent) -> None:
    """Движение ползунка — не запуск: счётчик ячеек не растёт."""
    await run(kernel, SLIDER)
    before = kernel.count

    await kernel.deliver(
        CommOrder(comm_id="нет такого", data={"method": "update"}, timeout_ms=5000),
    )

    assert kernel.count == before


async def test_message_to_a_cold_session_is_refused() -> None:
    """Ядра нет — модели нет: поднимать его ради сообщения бессмысленно."""
    agent = Agent()
    with pytest.raises(KernelGoneError):
        await agent.deliver(
            CommOrder(comm_id="любой", data={}, timeout_ms=5000),
        )
