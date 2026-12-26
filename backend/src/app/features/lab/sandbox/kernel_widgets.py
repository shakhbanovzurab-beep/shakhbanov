"""Виджеты: канал comm поверх протокола ядра и перехват печати виджетом `Output`.

Сосед `worker.py` по каталогу и часть самого ядра: приложения не касается и
ничего из него не импортирует.
"""

import base64
import contextlib
import sys
from typing import TYPE_CHECKING, Any, cast

# Соседи по каталогу: ядро запускается файлом, и его каталог — первый в
# пути поиска. Проверке типов те же модули видны пакетом приложения —
# соседей по каталогу она не находит, а ветка `TYPE_CHECKING` исполняется
# только у неё.
if TYPE_CHECKING:
    from app.features.lab.sandbox import kernel_display as display
    from app.features.lab.sandbox import kernel_link as link
    from app.features.lab.sandbox import kernel_output as output
else:
    import kernel_display as display
    import kernel_link as link
    import kernel_output as output

# --- Виджеты -------------------------------------------------------------
#
# Виджет живёт в двух местах сразу: модель на стороне ядра и её отражение в
# браузере. Связывает их канал сообщений (comm) — тот же, что в настоящем
# Jupyter: при создании виджета ядро шлёт `comm_open` с полным состоянием,
# при изменении — `comm_msg` с изменившимися полями, и ровно так же приходят
# сообщения обратно, когда читатель двигает ползунок.
#
# Здесь канал реализован поверх того же построчного JSON, которым ядро
# разговаривает с агентом. Ничего специфичного для виджетов протокол не
# знает: `comm` — это просто ещё один вид сообщения.

# Реестр каналов виджетов. Появляется вместе с ipywidgets и остаётся пустым
# там, где библиотеки нет.
_comms: Any = None


def _binary(buffers: object) -> list[str]:
    """Двоичные части сообщения в виде base64.

    Их шлют виджеты с изображениями и массивами. JSON двоичного не носит, а
    терять эти части нельзя: без них модель на стороне браузера неполна.
    """
    if not buffers:
        return []
    parts: list[str] = []
    for buffer in buffers:  # type: ignore[attr-defined]
        raw = bytes(buffer) if not isinstance(buffer, bytes) else buffer
        parts.append(base64.b64encode(raw).decode("ascii"))
    return parts


def setup() -> None:
    """Подключает канал виджетов, если ipywidgets есть в песочнице.

    Отсутствие библиотеки — не ошибка: в песочнице её может не быть, и ядро
    обязано работать без неё. Поэтому всё внутри и под `suppress`.
    """
    global _comms  # noqa: PLW0603 — единственный реестр каналов процесса

    try:
        import comm  # noqa: PLC0415
        from comm.base_comm import BaseComm, CommManager  # noqa: PLC0415
    except ImportError:
        return

    class _Comm(BaseComm):
        """Канал к отражению виджета в браузере."""

        def publish_msg(
            self,
            msg_type: str,
            data: object = None,
            metadata: object = None,
            buffers: object = None,
            **keys: object,
        ) -> None:
            """Отправляет сообщение канала родителю — и дальше в браузер."""
            # Печать выталкивается первой: сообщение виджета имеет своё место
            # в выводе, и появиться раньше напечатанной перед ним строки оно
            # не должно.
            sys.stdout.flush()
            link.emit(
                {
                    "kind": "comm",
                    "msg_type": msg_type,
                    "comm_id": self.comm_id,
                    "target_name": str(keys.get("target_name") or self.target_name),
                    "data": data or {},
                    "metadata": metadata or {},
                    "buffers": _binary(buffers),
                },
            )

    manager = CommManager()
    _comms = manager
    comm.create_comm = _Comm
    comm.get_comm_manager = lambda: manager

    # `display` и `clear_output` из IPython уводятся на наши: виджеты и
    # половина научных библиотек показывают себя именно ими, а настоящие без
    # живого ядра IPython просто печатают repr и управляющие последовательности
    # терминала. Без подмены `interact` дописывал бы каждый новый результат к
    # предыдущим вместо того, чтобы заменять их.
    with contextlib.suppress(ImportError):
        import IPython.core.display_functions as functions  # noqa: PLC0415
        import IPython.display as display_module  # noqa: PLC0415

        # Через `cast`: у настоящих функций подпись шире нашей, а нужна нам
        # ровно та часть, которой пользуются виджеты и научные библиотеки.
        display_module.display = cast("Any", display.show)
        functions.display = cast("Any", display.show)
        display_module.clear_output = cast("Any", _clear)
        functions.clear_output = cast("Any", _clear)

    _capture_output_widget()


def _clear(wait: bool = False) -> None:
    """Очищает вывод открытого виджета `Output`.

    Настоящий `clear_output` разговаривает с ядром IPython, которого здесь
    нет, и без подмены печатает в поток управляющую последовательность. Внутри
    виджета это означало бы, что результат `interact` не заменяется новым, а
    копится под ползунком.

    Аргумент `wait` принимается ради совместимости подписи: очистка здесь и
    так происходит одновременно с приходом нового вывода.
    """
    del wait
    sys.stdout.flush()
    if output.captured:
        output.captured[-1].outputs = ()


def _capture_output_widget() -> None:
    """Учит виджет `Output` перехватывать печать.

    В настоящем Jupyter он ловит вывод через ядро IPython, которого здесь нет,
    и без этой замены `with out:` не делает ничего: напечатанное уходит в
    ячейку, а виджет остаётся пустым. Через `Output` работает `interact` — то
    есть без перехвата не работает и он.
    """
    try:
        from ipywidgets.widgets.widget_output import Output  # noqa: PLC0415
    except ImportError:
        return

    def enter(self: Any) -> Any:
        sys.stdout.flush()
        output.captured.append(self)
        return self

    def leave(self: Any, *_exc: object) -> bool:
        sys.stdout.flush()
        if output.captured and output.captured[-1] is self:
            output.captured.pop()
        return False

    Output.__enter__ = enter
    Output.__exit__ = leave


def deliver(request: dict[str, Any]) -> None:
    """Отдаёт пришедшее из браузера сообщение виджету.

    Это вторая половина канала: без неё ползунок двигался бы только на
    картинке, а обработчик в Python не срабатывал бы никогда.
    """
    if _comms is None:
        return
    payload = request.get("comm") or {}
    buffers = [base64.b64decode(part) for part in payload.get("buffers", [])]
    message = {
        "content": {
            "comm_id": payload.get("comm_id", ""),
            "data": payload.get("data", {}),
        },
        "buffers": buffers,
        "metadata": {},
    }
    kind = payload.get("msg_type", "comm_msg")
    if kind == "comm_close":
        _comms.comm_close(None, None, message)
    else:
        _comms.comm_msg(None, None, message)
