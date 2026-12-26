"""Команды агента интерфейсу и квитанции о них.

Словарь общий для трёх сторон: инструмент агента строит команду, поток
доставляет её в браузер, реестр блоков исполняет. Формы обязаны совпадать с
`frontend/src/features/leo/types.ts` поле в поле — расхождение проявится не в
CI, а у читателя, поэтому его сторожит контрактный тест.

Команда едет полезной нагрузкой прерывания графа, а не отдельным событием
перед ним. Причина не косметическая: при возобновлении LangGraph выполняет
тело узла заново, и всё, что узел успел написать в поток до `interrupt`,
уходит читателю второй раз. Команда, отправленная так, была бы исполнена
браузером дважды — переход, а позже и запуск кода.

Команды делятся на безобидные и разрушительные. Первые ничего не теряют:
перейти, показать блок, запустить, проверить. Вторые затирают работу читателя —
перезапись непустого кода, удаление ячейки, сброс блока, — и по §9 постановки
требуют подтверждения.

Спрашивает интерфейс, а не агент, и по устройству канала иначе быть не может:
живое состояние блока есть только в браузере, а граф в этот момент стоит на
прерывании и ждёт квитанции. Отказ читателя приезжает обычной квитанцией с
`ok: false` — для агента это такой же исход, как неудача.

Отдельно стоят команды осмотра. Они ничего не меняют и подтверждения не
требуют, но часть из них считает: чтобы узнать, что лежит в переменной, надо
спросить об этом ядро. Такой запуск идёт в то же ядро и по тем же лимитам, что
у читателя, — отдельного пути исполнения нет (§10), — но ячейки не создаёт и
вывода читателю не показывает: это служебный код агента, и ноутбук он
засорять не должен. Код складывает браузер по языку блока; агент передаёт имя
переменной, а не выражение.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.features.lab.limits import MAX_CODE_CHARS, MAX_PACKAGES_PER_INSTALL
from app.features.leo.page import LabBlockSnapshot

# Имя переменной или таблицы, а не выражение: инструменты осмотра не принимают
# произвольный код, и подстановка в служебный запуск должна быть безопасной по
# построению, а не по внимательности того, кто её собирает.
IDENTIFIER = r"^[A-Za-z_][A-Za-z0-9_]*$"

# Сколько строк показывать в образце. Больше полусотни — это уже не «взглянуть
# на данные», а пересказ таблицы в переписку.
MAX_SAMPLE_ROWS = 50

# Сколько колонок агент вправе назвать ожидаемыми: шире таблицы в заданиях не
# встречаются, а список без предела уехал бы в состояние графа.
MAX_EXPECTED_COLUMNS = 64

# Вариантов ответа в вопросе читателю. Два — минимум, иначе это не вопрос;
# больше пяти — список, в котором выбирать дольше, чем ответить словами.
MAX_OPTIONS = 5

# Столько же принимает `NoteCreate`: заметка едет в тот же эндпоинт, что и
# фрагмент, выделенный руками.
MAX_NOTE_CHARS = 2000


class NavigateCommand(BaseModel):
    """Перейти по маршруту сайта.

    Маршрут, а не адрес: уводить читателя на чужой домен агент не вправе.
    """

    type: Literal["navigate"] = "navigate"
    route: Annotated[str, Field(min_length=1, max_length=300, pattern=r"^/[^\s]*$")]


class OpenArticleCommand(BaseModel):
    """Открыть материал блога по слагу."""

    type: Literal["open_article"] = "open_article"
    slug: Annotated[str, Field(min_length=1, max_length=200)]


class FocusBlockCommand(BaseModel):
    """Сделать блок страницы текущим и показать его читателю."""

    type: Literal["focus_block"] = "focus_block"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]


class WriteCodeCommand(BaseModel):
    """Вписать код в блок.

    Без указания ячейки код идёт в последнюю кодовую: именно её читатель имеет
    в виду, когда говорит «впиши сюда». Перезапись непустой работы читателя
    требует подтверждения.
    """

    type: Literal["write_code"] = "write_code"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]
    code: Annotated[str, Field(max_length=MAX_CODE_CHARS)]
    cell_id: Annotated[str | None, Field(max_length=128)] = None


class EditCellRangeCommand(BaseModel):
    """Заменить строки внутри ячейки, не переписывая её целиком.

    «Поменяй окно на семь дней» — это правка одной строки, а не повод стереть
    работу читателя и написать заново. Строки нумеруются с единицы, `to`
    включительно.
    """

    type: Literal["edit_cell_range"] = "edit_cell_range"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]
    cell_id: Annotated[str | None, Field(max_length=128)] = None
    first_line: Annotated[int, Field(ge=1)]
    last_line: Annotated[int, Field(ge=1)]
    replacement: Annotated[str, Field(max_length=MAX_CODE_CHARS)]


class AppendCellCommand(BaseModel):
    """Дописать ячейку в конец ноутбука."""

    type: Literal["append_cell"] = "append_cell"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]
    kind: Literal["code", "text"] = "code"
    source: Annotated[str, Field(max_length=MAX_CODE_CHARS)] = ""


class InsertCellCommand(BaseModel):
    """Вставить ячейку после названной.

    Многошаговая задача идёт ячейками, как её вёл бы человек: данные, модель,
    обучение, оценка. Вставка в середину нужна, когда шаг забыли, а
    переписывать ноутбук целиком ради него незачем.
    """

    type: Literal["insert_cell"] = "insert_cell"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]
    after_cell_id: Annotated[str | None, Field(max_length=128)] = None
    kind: Literal["code", "text"] = "code"
    source: Annotated[str, Field(max_length=MAX_CODE_CHARS)] = ""


class MoveCellCommand(BaseModel):
    """Передвинуть ячейку на одну позицию.

    В ядре с состоянием порядок ячеек значим: переменная из ячейки выше
    существует, из ячейки ниже — ещё нет.
    """

    type: Literal["move_cell"] = "move_cell"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]
    cell_id: Annotated[str, Field(min_length=1, max_length=128)]
    direction: Literal[-1, 1]


class StopExecutionCommand(BaseModel):
    """Прервать счёт. Ничего не теряет: остановленное просто не досчиталось."""

    type: Literal["stop_execution"] = "stop_execution"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]


class RestartKernelCommand(BaseModel):
    """Перезапустить ядро.

    Переменные теряются все до единой, поэтому интерфейс спросит подтверждения.
    Это не способ починить ошибку, а способ выйти из испорченного состояния —
    и после него ячейки надо переиграть с начала.
    """

    type: Literal["restart_kernel"] = "restart_kernel"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]


class InstallPackagesCommand(BaseModel):
    """Поставить пакеты в песочницу читателя.

    Меняет окружение и стоит трафика, поэтому требует подтверждения. Ставится
    только колёсами и только через тот же путь, что у читателя: ячейка с
    `%pip install`. Имена пакетов уже разобраны и собраны заново.
    """

    type: Literal["install_packages"] = "install_packages"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]
    packages: Annotated[list[str], Field(min_length=1, max_length=MAX_PACKAGES_PER_INSTALL)]


class DeleteCellCommand(BaseModel):
    """Удалить ячейку. Чужую — только с подтверждения."""

    type: Literal["delete_cell"] = "delete_cell"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]
    cell_id: Annotated[str, Field(min_length=1, max_length=128)]


class RunBlockCommand(BaseModel):
    """Запустить блок или одну его ячейку."""

    type: Literal["run_block"] = "run_block"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]
    cell_id: Annotated[str | None, Field(max_length=128)] = None


class RunAllCommand(BaseModel):
    """Выполнить все ячейки ноутбука по порядку."""

    type: Literal["run_all"] = "run_all"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]


class CheckExerciseCommand(BaseModel):
    """Отправить решение на проверку и получить вердикт по пунктам."""

    type: Literal["check_exercise"] = "check_exercise"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]


class ResetBlockCommand(BaseModel):
    """Вернуть блок к заготовке. Работа читателя при этом теряется."""

    type: Literal["reset_block"] = "reset_block"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]


class ReadOutputsCommand(BaseModel):
    """Прочитать полный вывод блока или ячейки.

    Со снимком страницы приезжает дайджест: форма таблицы, первые строки,
    класс ошибки. Этого хватает, чтобы решить, что делать дальше, и не хватает,
    когда надо посмотреть на данные. Полный вывод остался в браузере — команда
    забирает его оттуда и ничего не исполняет.
    """

    type: Literal["read_outputs"] = "read_outputs"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]
    cell_id: Annotated[str | None, Field(max_length=128)] = None


class DescribeDataFrameCommand(BaseModel):
    """Показать форму и сводку таблицы, лежащей в переменной.

    Имя переменной, а не код: агент не передаёт сюда произвольный код — код
    складывает браузер по языку блока (§5). Запуск служебный: он идёт в то же
    ядро, что и работа читателя, но ячейки в ноутбуке не создаёт.
    """

    type: Literal["describe_dataframe"] = "describe_dataframe"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]
    name: Annotated[str, Field(min_length=1, max_length=64, pattern=IDENTIFIER)]


class SampleRowsCommand(BaseModel):
    """Показать первые строки таблицы или переменной.

    Для SQL имя — это таблица набора данных, для ноутбука — переменная в ядре.
    Разбирать, что именно имелось в виду, будет браузер: язык блока знает он.
    """

    type: Literal["sample_rows"] = "sample_rows"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]
    name: Annotated[str, Field(min_length=1, max_length=64, pattern=IDENTIFIER)]
    limit: Annotated[int, Field(ge=1, le=MAX_SAMPLE_ROWS)] = 10


class ListVariablesCommand(BaseModel):
    """Перечислить, что живёт в ядре блока.

    Ядро держит состояние, и «переменная есть» — это факт о ядре, а не о
    тексте ячеек. Написанная, но не выполненная ячейка переменной не создаёт.
    """

    type: Literal["list_kernel_variables"] = "list_kernel_variables"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]


class ExplainSqlCommand(BaseModel):
    """Показать план запроса, лежащего в блоке.

    Запрос берётся из блока, а не из аргумента: смотреть план чужого запроса,
    которого на странице нет, незачем, а произвольный SQL инструменты не
    принимают.
    """

    type: Literal["explain_sql"] = "explain_sql"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]


class CompareResultCommand(BaseModel):
    """Сверить, что вышло, с тем, чего агент ждал.

    Сверка идёт по полному результату в браузере, а не по дайджесту, и
    отвечает про настоящий вывод: ожидание агент назвать волен, а вот
    расхождение придёт как есть. Это средство отладки, а не вердикт — зачёт
    выдаёт только `check_exercise`.
    """

    type: Literal["compare_result"] = "compare_result"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]
    columns: Annotated[list[str], Field(max_length=MAX_EXPECTED_COLUMNS)] = Field(
        default_factory=list,
    )
    row_count: Annotated[int | None, Field(ge=0)] = None


class SetCellKindCommand(BaseModel):
    """Сменить вид ячейки: код или текст.

    Пояснение к разбору — это текстовая ячейка, а не комментарий в коде и не
    ячейка, которую забыли переключить и которая падает при запуске.
    """

    type: Literal["set_cell_kind"] = "set_cell_kind"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]
    cell_id: Annotated[str, Field(min_length=1, max_length=128)]
    kind: Literal["code", "text"]


class RestorePreviousCodeCommand(BaseModel):
    """Вернуть код, который был до правки агента.

    Откат своей правки, а не работы читателя: браузер помнит, что лежало в
    блоке перед тем, как агент туда написал, и возвращает именно это. Если
    последним писал читатель, откатывать нечего — и это будет сказано прямо.
    """

    type: Literal["restore_previous_code"] = "restore_previous_code"
    block_id: Annotated[str, Field(min_length=1, max_length=128)]


class AskUserCommand(BaseModel):
    """Задать читателю вопрос и дождаться ответа.

    Единственный законный способ переспросить (§5.F). Вопрос уходит в панель
    вариантами, а не свободной строкой: выбрать проще, чем формулировать, а
    агенту нужен разбираемый ответ, а не пересказ.

    Отсутствие ответа — тоже ответ: читатель вправе закрыть вопрос, и тогда
    приедет квитанция с `ok: false`.
    """

    type: Literal["ask_user"] = "ask_user"
    question: Annotated[str, Field(min_length=1, max_length=500)]
    options: Annotated[list[str], Field(min_length=2, max_length=MAX_OPTIONS)]


class RecordNoteCommand(BaseModel):
    """Сохранить фрагмент в заметки читателя.

    Запись в аккаунт, а значит — только с подтверждения (§9). Пишет браузер в
    сессии читателя, а не сервер за него: заметка принадлежит человеку, и
    появляться она должна оттого, что он согласился, а не оттого, что агент
    решил.
    """

    type: Literal["record_note"] = "record_note"
    text: Annotated[str, Field(min_length=1, max_length=MAX_NOTE_CHARS)]
    comment: Annotated[str | None, Field(max_length=MAX_NOTE_CHARS)] = None


LeoCommand = Annotated[
    NavigateCommand
    | OpenArticleCommand
    | FocusBlockCommand
    | WriteCodeCommand
    | EditCellRangeCommand
    | AppendCellCommand
    | InsertCellCommand
    | MoveCellCommand
    | DeleteCellCommand
    | StopExecutionCommand
    | RestartKernelCommand
    | InstallPackagesCommand
    | RunBlockCommand
    | RunAllCommand
    | CheckExerciseCommand
    | ResetBlockCommand
    | ReadOutputsCommand
    | DescribeDataFrameCommand
    | SampleRowsCommand
    | ListVariablesCommand
    | ExplainSqlCommand
    | CompareResultCommand
    | SetCellKindCommand
    | RestorePreviousCodeCommand
    | AskUserCommand
    | RecordNoteCommand,
    Field(discriminator="type"),
]


class CommandOutcome(BaseModel):
    """Квитанция: что вышло у команды.

    Без неё команда не считается выполненной. Агент не вправе сказать
    «перешёл», не получив подтверждения от той стороны, которая переходила.
    """

    ok: bool
    # Отчёт в одну строку — его агент и пересказывает читателю.
    note: Annotated[str, Field(max_length=2000)] = ""
    # Код блока после команды. Приходит с правок и нужен журналу действий:
    # «что стало» знает только та сторона, которая правила. У точечной правки
    # результат вообще не восстановить на сервере — строки склеивает клиент.
    code: Annotated[str | None, Field(max_length=MAX_CODE_CHARS)] = None
    # Свежий снимок блока после команды (§5). Отвечает на другой вопрос, чем
    # `code`: тот говорит, во что агент превратил код, а этот — как выглядит
    # блок сейчас. Без него агент действовал бы по картине, снятой в начале
    # хода: дописанной ячейки в ней нет, запущенная выглядит невыполненной, а
    # свой же прошлый шаг агенту не виден.
    block: LabBlockSnapshot | None = None


class CommandRequest(BaseModel):
    """Прерывание графа: что интерфейс должен сделать и под каким номером.

    `call_id` приходит от модели вместе с вызовом инструмента и возвращается
    обратно с квитанцией: по нему сходятся команда и её исход.
    """

    call_id: Annotated[str, Field(min_length=1, max_length=128)]
    command: LeoCommand
