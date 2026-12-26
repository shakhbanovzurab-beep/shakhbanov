"""Что агент видит на странице читателя.

Снимок собирает интерфейс и присылает с каждым вопросом: между репликами
читатель мог поменять всё — открыть другую статью, дописать ячейку, запустить
и получить ошибку. Агент, полагающийся на снимок прошлого хода, отвечает про
страницу, которой уже нет.

Формы повторяют `frontend/src/features/lab/lib/registry.ts` и
`frontend/src/features/lab/types.ts`. Расходиться им нельзя, а параллельную
форму выдумывать — тем более: снимок у страницы один.

Размеры ограничены здесь, а не «по совести отправителя». Снимок уходит в
состояние графа, состояние ложится в чекпоинт после каждого шага, и ноутбук на
тридцать ячеек с таблицами превратил бы каждый шаг в мегабайты. Поэтому
результат запуска приезжает дайджестом: форма таблицы, первые строки, класс
ошибки. Полный вывод остаётся в браузере — агент запросит его инструментом,
когда он понадобится.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.features.lab.schemas import ExecutionStatus, ExercisePhase, LabExerciseBrief, LabLanguage

# Блоков на странице. Восемь — потолок живых песочниц у читателя, двадцать
# берётся с запасом на статью, где блоков много, а запущен один.
MAX_BLOCKS = 20
MAX_CELLS = 100
MAX_SOURCE_CHARS = 20_000
# Сколько строк вывода везти в дайджесте. Достаточно, чтобы увидеть, что
# получилось, и мало, чтобы не пересказывать таблицу целиком.
MAX_PREVIEW_CHARS = 2_000
MAX_SELECTION_CHARS = 4_000

LabBlockKind = Literal["exercise", "notebook", "console"]


class LabCellView(BaseModel):
    """Ячейка ноутбука в том виде, в каком её видит агент."""

    id: Annotated[str, Field(min_length=1, max_length=128)]
    kind: Literal["code", "text"]
    source: Annotated[str, Field(max_length=MAX_SOURCE_CHARS)] = ""
    # Выполнялась ли ячейка в текущем ядре. Ядро с состоянием: переменная из
    # выполненной ячейки существует, из невыполненной — нет, и агенту это надо
    # знать до того, как он на неё сошлётся.
    executed: bool = False


class BlockResult(BaseModel):
    """Дайджест последнего запуска блока.

    Не сам результат: полная таблица и картинки в состояние агента не едут.
    Здесь ровно то, по чему принимается решение, — получилось или упало, какой
    формы вышли данные и на чём именно сломалось.
    """

    status: ExecutionStatus
    execution_count: int | None = None
    # Имена колонок: по ним агент понимает форму результата, не видя строк.
    columns: list[str] = Field(default_factory=list)
    row_count: int = 0
    # Первые строки печати и значений — как их увидел читатель.
    preview: Annotated[str, Field(max_length=MAX_PREVIEW_CHARS)] = ""
    # Класс ошибки и её текст: «NameError: name 'df' is not defined».
    error: Annotated[str | None, Field(max_length=1000)] = None


class LabBlockSnapshot(BaseModel):
    """Всё, что агент знает о блоке, не заглядывая в его внутренности."""

    id: Annotated[str, Field(min_length=1, max_length=128)]
    kind: LabBlockKind
    title: Annotated[str, Field(max_length=300)] = ""
    language: LabLanguage
    dataset_id: Annotated[str | None, Field(max_length=64)] = None
    # Условие задания. У ноутбука и консоли его нет.
    exercise: LabExerciseBrief | None = None
    # Код блока: у ноутбука — все кодовые ячейки подряд.
    code: Annotated[str, Field(max_length=MAX_SOURCE_CHARS)] = ""
    cells: Annotated[list[LabCellView], Field(max_length=MAX_CELLS)] = Field(
        default_factory=list,
    )
    phase: ExercisePhase | None = None
    last_result: BlockResult | None = None


class PageContext(BaseModel):
    """Страница, с которой пришёл вопрос."""

    # Маршрут сайта, а не полный адрес: чужой домен агенту знать незачем.
    route: Annotated[str, Field(max_length=300, pattern=r"^/[^\s]*$")] = "/"
    article_slug: Annotated[str | None, Field(max_length=200)] = None
    article_title: Annotated[str | None, Field(max_length=300)] = None
    series_slug: Annotated[str | None, Field(max_length=140)] = None
    course: Annotated[str | None, Field(max_length=128)] = None
    blocks: Annotated[list[LabBlockSnapshot], Field(max_length=MAX_BLOCKS)] = Field(
        default_factory=list,
    )
    # Блок, с которым читатель работал последним: «запусти» без уточнений
    # относится к нему.
    active_block_id: Annotated[str | None, Field(max_length=128)] = None
    # Фрагмент, выделенный читателем на странице, если он есть.
    selection: Annotated[str | None, Field(max_length=MAX_SELECTION_CHARS)] = None

    def block(self, block_id: str) -> LabBlockSnapshot | None:
        """Блок по идентификатору; `None` — такого на странице нет."""
        return next((item for item in self.blocks if item.id == block_id), None)

    def refreshed(self, block: LabBlockSnapshot) -> "PageContext":
        """Та же страница, но названный блок заменён свежим снимком.

        §4.2: после каждой своей мутации агент получает свежий снимок. Иначе
        он работает по картине, снятой в начале хода, — а её он сам же и
        поменял: дописанной ячейки в ней нет, запущенная выглядит
        невыполненной, и на собственный прошлый шаг сослаться нельзя.

        Блока может не оказаться: агент мог работать с тем, что появилось на
        странице после снимка. Тогда он добавляется — терять его незачем.
        """
        known = [item.id for item in self.blocks]
        if block.id in known:
            blocks = [block if item.id == block.id else item for item in self.blocks]
        else:
            blocks = [*self.blocks[: MAX_BLOCKS - 1], block]
        return self.model_copy(update={"blocks": blocks})

    @property
    def active(self) -> LabBlockSnapshot | None:
        """Текущий блок: названный интерфейсом либо единственный на странице."""
        if self.active_block_id is not None:
            return self.block(self.active_block_id)
        return self.blocks[0] if len(self.blocks) == 1 else None
