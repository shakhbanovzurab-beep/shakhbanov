"""Печать ячейки: общий буфер stdout и stderr, склейка и сторож.

Сосед `worker.py` по каталогу и часть самого ядра: приложения не касается и
ничего из него не импортирует.
"""

import io
import threading
import time
from typing import TYPE_CHECKING, Any, Final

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
MAX_OUTPUT_CHARS: Final = 200_000

# Порог склейки печати. Две тысячи символов — примерно экран текста; сотня
# миллисекунд — время, за которое человек не замечает задержки.
FLUSH_CHARS: Final = 2048
FLUSH_SECONDS: Final = 0.1

# Открытые сейчас виджеты `Output`: печать уходит в последний из них.
captured: list[Any] = []


class Sink:
    """Общий буфер печати: и stdout, и stderr пишут сюда.

    Буфер один на оба потока намеренно — только так сохраняется порядок, в
    котором читатель их печатал. Раздельные буферы переставляли бы
    предупреждение перед строкой, которая его вызвала.

    Склейка обязательна не ради экономии. Без неё `print` в цикле на двести
    тысяч итераций превращался в шестьдесят пять тысяч отдельных сообщений
    протокола: каждое надо разобрать, переслать и отрисовать, и ноутбук
    ложился раньше, чем срабатывал потолок вывода. Кусок отправляется, когда
    накопился или когда прошло достаточно времени, — второе и делает вывод
    потоком, а не пачкой в конце.
    """

    def __init__(self) -> None:
        self._chunks: list[str] = []
        self._name = "stdout"
        self._size = 0
        self._sent_at = time.monotonic()
        self.used = 0
        self.truncated = False

    def write(self, name: str, text: str) -> None:
        """Кладёт написанное в буфер, отправляя накопленное по мере надобности."""
        with link.guard:
            # Пока открыт виджет `Output`, печать принадлежит ему, а не
            # ячейке: на этом стоит `interact` и всё, что показывает
            # результат под ползунком.
            if captured:
                target = captured[-1]
                if name == "stderr":
                    target.append_stderr(text)
                else:
                    target.append_stdout(text)
                return
            self._write(name, text)

    def _write(self, name: str, text: str) -> None:
        """То же под уже взятым замком."""
        if name != self._name:
            self.flush()
            self._name = name

        room = max(MAX_OUTPUT_CHARS - self.used, 0)
        if room == 0:
            self._report_limit()
            return

        piece = text[:room]
        self.used += len(piece)
        self._chunks.append(piece)
        self._size += len(piece)
        overdue = time.monotonic() - self._sent_at >= FLUSH_SECONDS
        if self._size >= FLUSH_CHARS or overdue:
            self.flush()

    def flush(self) -> None:
        """Отправляет накопленное родителю."""
        with link.guard:
            if not self._chunks:
                return
            link.emit({"kind": "stream", "name": self._name, "text": "".join(self._chunks)})
            self._chunks.clear()
            self._size = 0
            self._sent_at = time.monotonic()

    def _report_limit(self) -> None:
        """Один раз сообщает, что дальше вывод не показывается."""
        if self.truncated:
            return
        self.truncated = True
        self.flush()
        self._name = "stderr"
        self._chunks.append(f"\n[вывод обрезан: больше {MAX_OUTPUT_CHARS} символов]\n")
        self.flush()


def watch(sink: "Sink", stop: threading.Event) -> None:
    """Выталкивает накопленную печать, пока считается ячейка.

    Без сторожа склейка держала бы вывод до следующей записи, а её может не
    быть: `print("считаю")` перед долгой обработкой — самый обычный приём в
    ноутбуке, и строка обязана появиться сразу, а не вместе с результатом.
    Ровно этот случай терялся и при остановке по таймауту: напечатанное
    оставалось в буфере убитой ячейки.
    """
    while not stop.wait(FLUSH_SECONDS):
        sink.flush()


class Stream(io.TextIOBase):
    """Подмена stdout или stderr: пишет в общий буфер, а не в дескриптор."""

    def __init__(self, name: str, sink: Sink) -> None:
        self._name = name
        self._sink = sink

    def write(self, text: str) -> int:
        """Отдаёт написанное буферу и отчитывается о полной длине.

        Длина возвращается настоящая, а не усечённая: код читателя вправе
        проверять её, и обрезка вывода — не его дело.
        """
        self._sink.write(self._name, text)
        return len(text)

    def flush(self) -> None:
        """Выталкивает накопленное: порядок с картинками и значениями важен."""
        self._sink.flush()

    def writable(self) -> bool:
        """Поток только на запись."""
        return True

    def isatty(self) -> bool:
        """Терминала нет: библиотеки не должны включать прогресс-бары."""
        return False
