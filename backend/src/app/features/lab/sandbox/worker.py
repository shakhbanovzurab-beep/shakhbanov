"""Учебное ядро Python: процесс, в котором исполняется код читателя.

Файл намеренно самостоятельный — он не импортирует ни `app`, ни FastAPI, ни
что-либо ещё из приложения. Причина простая: это единственный процесс в
системе, куда попадает присланный код, и всё, до чего он может дотянуться
импортом, становится частью поверхности атаки. Здесь только стандартная
библиотека, объявленный набор учебных пакетов и соседи по каталогу —
`charts`, `datastore`, `spark` и части самого ядра `kernel_*`: они живут в
той же песочнице и приложения не касаются тоже. Пакет приложения ядро
называет только для проверки типов, под `TYPE_CHECKING`, и исполняется эта
ветка лишь у неё.

Запускается родителем как обычный скрипт и разговаривает с ним построчным
JSON: на вход приходит `{"code": ..., "count": N}`, на выход уходит поток
кусков вывода и завершающее `done`. Поток — не украшение: `print` в цикле
обязан появляться в ноутбуке по мере счёта, а не одним куском в конце.

Ограничения ресурсов ставятся здесь же, на себя, а не родителем через
`preexec_fn`: тот выполняется между fork и exec, где в многопоточном процессе
безопасно почти ничего. Мягкий и жёсткий пределы ставятся равными — поднять
жёсткий предел обратно может только процесс с CAP_SYS_RESOURCE, а у ядра
capabilities сняты все.
"""

import base64
import builtins
import json
import linecache
import os
import signal
import sys
import threading
import traceback
from types import FrameType
from typing import TYPE_CHECKING, Any, Final

# Сосед по каталогу, а не пакет приложения: ядро запускается файлом, и его
# каталог — первый в пути поиска.
import charts
import datastore
import spark as spark_session

# Соседи по каталогу: ядро запускается файлом, и его каталог — первый в
# пути поиска. Проверке типов те же модули видны пакетом приложения —
# соседей по каталогу она не находит, а ветка `TYPE_CHECKING` исполняется
# только у неё.
if TYPE_CHECKING:
    from app.features.lab.sandbox import kernel_display as display
    from app.features.lab.sandbox import kernel_link as link
    from app.features.lab.sandbox import kernel_output as output
    from app.features.lab.sandbox import kernel_resources as resources
    from app.features.lab.sandbox import kernel_widgets as widgets
else:
    import kernel_display as display
    import kernel_link as link
    import kernel_output as output
    import kernel_resources as resources
    import kernel_widgets as widgets

# Имя, под которым код читателя виден в трассировке. По нему же из трассировки
# вычищаются кадры самого ядра: читателю нужен его цикл, а не наш цикл чтения.
CELL: Final = "<ячейка>"


def _clean_traceback(error: BaseException) -> list[str]:
    """Трассировка без кадров самого ядра.

    Читателю нужен его цикл, а не наш цикл чтения: кадры с другими именами
    файлов только сбивают с толку и заодно раскрывают устройство исполнителя.
    """
    lines: list[str] = []
    for entry in traceback.extract_tb(error.__traceback__):
        if entry.filename == CELL:
            place = f"  строка {entry.lineno}"
            lines.append(f"{place}: {entry.line}" if entry.line else place)
    return lines


def _handle(code: str, count: int, scope: dict[str, Any]) -> str:
    """Исполняет код ячейки и отправляет всё, что он выдал.

    Перед каждым сообщением, у которого своё место в выводе — ошибкой,
    картинкой, значением, — накопленная печать выталкивается: иначе график
    оказался бы раньше строки, напечатанной до него.
    """
    import ast  # noqa: PLC0415 — разбор нужен только на исполнении

    # Трассировка показывает саму строку, а не только её номер: код ячейки
    # нигде не лежит файлом, и без этой записи `traceback` знает лишь номер.
    linecache.cache[CELL] = (len(code), None, code.splitlines(keepends=True), CELL)

    try:
        parsed = ast.parse(code, filename=CELL, mode="exec")
    except SyntaxError as error:
        sys.stdout.flush()
        link.emit(
            {
                "kind": "error",
                "ename": type(error).__name__,
                "evalue": str(error.msg),
                "traceback": [f"  строка {error.lineno}: {(error.text or '').rstrip()}"],
            },
        )
        return "error"

    # Значение последнего выражения показывается как `Out[7]` — так ведёт себя
    # ноутбук, и разбор ячейки повторяет его буквально.
    tail: ast.expr | None = None
    if parsed.body and isinstance(parsed.body[-1], ast.Expr):
        last = parsed.body.pop()
        tail = last.value if isinstance(last, ast.Expr) else None

    value: object = None
    try:
        if parsed.body:
            # Ровно то, ради чего ядро и существует: учебная среда исполняет
            # код читателя. Безопасность здесь обеспечивает не отказ от exec,
            # а всё остальное — контейнер без сети, корень только на чтение,
            # непривилегированный пользователь, пределы ресурсов и таймаут
            # снаружи процесса.
            exec(compile(parsed, CELL, "exec"), scope)  # noqa: S102  # nosec B102
        if tail is not None:
            # Значение последнего выражения — как `Out[7]` в ноутбуке.
            # `literal_eval` здесь не подходит по существу: ячейка вправе
            # вернуть датафрейм, а не литерал.
            value = eval(  # noqa: S307  # nosec B307
                compile(ast.Expression(tail), CELL, "eval"),
                scope,
            )
    except BaseException as error:  # noqa: BLE001 — падение ячейки не должно ронять ядро
        sys.stdout.flush()
        link.emit(
            {
                "kind": "error",
                "ename": type(error).__name__,
                "evalue": str(error),
                "traceback": _clean_traceback(error),
            },
        )
        return "error"

    sys.stdout.flush()
    for image in display.figures():
        link.emit(image)

    if value is not None:
        display.present(value, count)
    return "success"


def _answer_bind(request: dict[str, Any], scope: dict[str, Any]) -> None:
    """Кладёт присланный датафрейм в переменную сессии.

    Ячейкой это не считается: кода нет, счётчик не растёт, состояние не
    сбрасывается. Ответ такой же, как у сообщения виджету, — ошибкой или
    молчаливым «готово».
    """
    try:
        name = datastore.checked_name(str(request["bind"]["name"]))
        scope[name] = datastore.read(base64.b64decode(request["bind"]["arrow"]))
    except Exception as error:  # noqa: BLE001 — отказ приезжает читателю, ядро живёт
        link.emit(
            {
                "kind": "error",
                "ename": type(error).__name__,
                "evalue": str(error),
                "traceback": [],
            },
        )
    link.emit({"kind": "done", "status": "success"})


def _fresh_scope() -> dict[str, Any]:
    """Пустая область видимости ячейки.

    `display` кладётся сюда наравне со встроенными именами: в ноутбуке он есть
    всегда, и читатель, пришедший из Jupyter, ищет именно его.

    В песочнице с JVM к ним добавляется `spark` — так же, как он есть в
    Databricks и в любом учебном ноутбуке: писать `SparkSession.builder` в
    каждой ячейке никто не должен.
    """
    scope: dict[str, Any] = {
        "__name__": "__main__",
        "__builtins__": builtins,
        "display": display.show,
        # Данные среды: обзор наборов и обмен результатами между языками.
        # Имя короткое намеренно — его набирают руками в каждой второй ячейке.
        "lab": datastore.Lab(),
    }
    if resources.FLAVOR == resources.SPARK:
        scope["spark"] = spark_session.Lazy()
    return scope


def _answer_comm(request: dict[str, Any]) -> None:
    """Отдаёт сообщение виджету и отвечает так же, как на ячейку.

    Ячейкой это не считается: код не исполняется, состояние не сбрасывается,
    счётчик не растёт. Но обработчик читателя вправе напечатать и показать
    что угодно, поэтому вывод собирается тем же способом.
    """
    sink = output.Sink()
    sys.stdout = output.Stream("stdout", sink)
    sys.stderr = output.Stream("stderr", sink)
    try:
        widgets.deliver(request)
    except Exception as error:  # noqa: BLE001 — падение обработчика не роняет ядро
        link.emit(
            {
                "kind": "error",
                "ename": type(error).__name__,
                "evalue": str(error),
                "traceback": _clean_traceback(error),
            },
        )
    finally:
        sink.flush()
        sys.stdout = sys.__stdout__
        sys.stderr = sys.__stderr__
    link.emit({"kind": "done", "status": "success"})


def _interrupted(_signum: int, _frame: FrameType | None) -> None:
    """Прерывание счёта: превращается в обычное исключение внутри ячейки."""
    message = "выполнение остановлено"
    raise KeyboardInterrupt(message)


def main() -> None:
    """Цикл ядра: читает задания родителя, пока канал не закроется."""
    # Оба служебных дескриптора уводятся в двойники, а исходные закрываются
    # от кода читателя. Первый уходит в поток ошибок: библиотека, печатающая
    # мимо Python (а такие есть среди научных), попадёт в журнал контейнера, а
    # не в середину JSON. Нулевой уходит в пустоту: чтение stdin из ячейки
    # обязано давать конец файла, а не задание, присланное родителем.
    link.connect(
        incoming=os.fdopen(os.dup(0), encoding="utf-8"),
        outgoing=os.fdopen(os.dup(1), "w", encoding="utf-8"),
    )
    os.dup2(2, 1)
    empty = os.open(os.devnull, os.O_RDONLY)
    os.dup2(empty, 0)
    os.close(empty)
    sys.stdin = open(os.devnull, encoding="utf-8")  # noqa: SIM115, PTH123 — живёт до конца процесса
    builtins.input = link.ask
    signal.signal(signal.SIGINT, _interrupted)
    os.register_at_fork(after_in_child=link.mute)

    # Область видимости на сессию, а не на процесс. Ноутбук, консоль и каждое
    # задание страницы — свои сессии одного читателя: переменные у них
    # раздельные, а ядро общее. Контейнер на каждую стоил бы сотню мегабайт,
    # словарь — килобайты.
    scopes: dict[str, dict[str, Any]] = {}
    resources.preload()
    widgets.setup()
    charts.install(display.show, link.emit)
    # Про JVM знает ядро, а не хранилище: датафрейм в песочнице со Spark
    # должен быть Spark, и решается это здесь.
    datastore.install(spark_session.Lazy if resources.FLAVOR == resources.SPARK else None)
    resources.apply_limits()
    link.emit({"kind": "ready"})

    for line in link.orders:
        request = json.loads(line)
        # Сообщение виджета — не ячейка: код не исполняется, состояние не
        # сбрасывается, счётчик не растёт. Обработчик читателя при этом
        # вправе напечатать и показать что угодно, поэтому вывод собирается
        # тем же способом.
        session = str(request.get("session", "default"))
        if "comm" in request:
            _answer_comm(request)
            continue

        # Датафрейм из API: результат `%%sql`, посчитанный на учебной базе.
        # Приезжает готовым — сходить за ним отсюда некуда.
        if "bind" in request:
            _answer_bind(request, scopes.setdefault(session, _fresh_scope()))
            continue

        if not request.get("keep_state", False) or session not in scopes:
            scopes[session] = _fresh_scope()
        scope = scopes[session]
        sink = output.Sink()
        sys.stdout = output.Stream("stdout", sink)
        sys.stderr = output.Stream("stderr", sink)
        stop = threading.Event()
        watchdog = threading.Thread(target=output.watch, args=(sink, stop), daemon=True)
        watchdog.start()
        try:
            status = _handle(request["code"], int(request.get("count", 0)), scope)
        finally:
            stop.set()
            watchdog.join(timeout=output.FLUSH_SECONDS * 2)
            sink.flush()
            sys.stdout = sys.__stdout__
            sys.stderr = sys.__stderr__
        link.emit({"kind": "done", "status": status})


if __name__ == "__main__":
    main()
