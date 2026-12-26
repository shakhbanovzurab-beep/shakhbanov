"""Блоки сообщения Leo.

Формат задан спецификацией контракта сообщений Leo.
Фронтенд не знает, что делал агент: он рисует список блоков, который вернул
бэкенд. Поэтому набор типов закрытый, а поля совпадают со спецификацией
буква в букву. Единственное расширение — `quote`: в макете нет типа для
приводимого текста, а он нужен, и добавляется здесь явно.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.features.leo import labels
from app.shared.code_highlight import CodeToken
from app.shared.enums import Locale

MAX_TABLE_ROWS = 20
COLLAPSE_AFTER_LINES = 12

# Языки, которые песочница умеет исполнять: у их блоков есть кнопка запуска.
# Тот же список, что у витрины: исполнитель у чата и у ноутбука один.
RUNNABLE_LANGS = frozenset({"python", "sql", "pyspark"})

BlockType = Literal["text", "tool", "code", "table", "math", "chart", "quote", "cite"]
ToolStatus = Literal["ok", "error", "running"]
ChartKind = Literal["bar", "line", "area"]
MessageRole = Literal["user", "assistant"]


class TextBlock(BaseModel):
    """Обычная реплика. Markdown допускается, но без заголовков."""

    type: Literal["text"] = "text"
    role: MessageRole = "assistant"
    text: str


class ToolBlock(BaseModel):
    """След вызова инструмента: на чём основан ответ."""

    type: Literal["tool"] = "tool"
    tool: str
    note: str | None = None
    status: ToolStatus = "ok"


class CodeBlock(BaseModel):
    """Python или SQL. Может запускаться в песочнице."""

    type: Literal["code"] = "code"
    lang: str
    title: str | None = None
    runtime: str | None = None
    code: str
    runnable: bool = False
    # Подсветка отдаётся токенами, а не разметкой: фронтенд раскрашивает их
    # теми же классами, что и код в статьях, а исходный текст остаётся целым
    # для копирования и запуска. None — язык, который подсветить нечем.
    tokens: list[list[CodeToken]] | None = None

    @property
    def is_long(self) -> bool:
        """Блок длиннее порога сворачивания. Состояние держит фронтенд."""
        return self.code.count("\n") + 1 > COLLAPSE_AFTER_LINES


class TableBlock(BaseModel):
    """Результат SQL-запроса или датафрейм."""

    type: Literal["table"] = "table"
    columns: list[str]
    rows: list[list[str | int | float | None]]
    note: str | None = None

    def truncated(self, locale: Locale) -> "TableBlock":
        """Обрезает вывод: фронтенд показывает «ещё N строк» на языке читателя."""
        if len(self.rows) <= MAX_TABLE_ROWS:
            return self
        hidden = labels.rows(len(self.rows) - MAX_TABLE_ROWS, locale)
        more = f"{hidden} more" if locale == Locale.EN else f"ещё {hidden}"
        return self.model_copy(
            update={
                "rows": self.rows[:MAX_TABLE_ROWS],
                "note": f"{self.note + ' · ' if self.note else ''}{more}",
            },
        )


class MathBlock(BaseModel):
    """LaTeX-выражение с подписью. Поле latex идёт без обёрток $$."""

    type: Literal["math"] = "math"
    latex: str
    caption: str | None = None


class ChartPoint(BaseModel):
    """Одна точка ряда."""

    label: str
    value: float


class ChartBlock(BaseModel):
    """Данные, а не картинка: фронтенд рисует их в палитре сайта."""

    type: Literal["chart"] = "chart"
    kind: ChartKind = "bar"
    title: str | None = None
    series: list[ChartPoint]
    highlight: str | None = None


class QuoteBlock(BaseModel):
    """Выделенная цитата: фрагмент материала или чужая формулировка.

    Расширение контракта: в макете такого типа нет, там `cite` — карточка
    статьи-источника, а не сам приводимый текст. Слаг в `source` связывает
    цитату с материалом, откуда она взята, чтобы её можно было проверить.
    """

    type: Literal["quote"] = "quote"
    text: str
    author: str | None = None
    source: str | None = None


class CiteBlock(BaseModel):
    """Карточка материала, на который опирается ответ."""

    type: Literal["cite"] = "cite"
    slug: str
    title: str
    meta: str | None = None


Block = Annotated[
    TextBlock
    | ToolBlock
    | CodeBlock
    | TableBlock
    | MathBlock
    | ChartBlock
    | QuoteBlock
    | CiteBlock,
    Field(discriminator="type"),
]


class MessageResponse(BaseModel):
    """Ответ POST /leo/messages."""

    message_id: str
    conversation_id: str
    blocks: list[Block]


class RunRequest(BaseModel):
    """Запрос на выполнение кода из блока."""

    lang: Literal["python", "sql", "pyspark"]
    code: Annotated[str, Field(min_length=1, max_length=20_000)]
    block_id: Annotated[str | None, Field(max_length=64)] = None


class ImageArtifact(BaseModel):
    """График из matplotlib: base64 без префикса `data:`.

    Только вывод запуска, а не блок сообщения: картинку рисует песочница,
    и модели в ответе возвращать её незачем — данные для графика у неё
    `chart`. Поэтому в `Block` этого типа нет.
    """

    type: Literal["image"] = "image"
    mime: Literal["image/png", "image/svg+xml"] = "image/png"
    data: str


RunArtifact = Annotated[TableBlock | ImageArtifact, Field(discriminator="type")]


class RunResponse(BaseModel):
    """Результат выполнения. Ошибка и таймаут приходят текстом в stdout."""

    status: Literal["ok", "error", "timeout", "unavailable"]
    stdout: str
    elapsed_ms: int
    artifacts: list[RunArtifact] = Field(default_factory=list)


class ThreadSummary(BaseModel):
    """Строка списка диалогов."""

    id: str
    title: str | None = None
    updated_at: str
    total_tokens: int


class FeedbackRequest(BaseModel):
    """Оценка ответа или жалоба на галлюцинацию."""

    message_id: str
    rating: Annotated[int, Field(ge=-1, le=1)]
    reason: Annotated[str | None, Field(max_length=2000)] = None
