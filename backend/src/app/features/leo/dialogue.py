"""Служебные инструменты: спросить, отчитаться, записать в заметки.

Группа F каталога — то, чем агент разговаривает с читателем, а не с его
страницей. Три разных повода, и каждый закрывает свою дыру.

Переспросить. Раньше у агента была одна возможность уточнить — написать вопрос
в ответе и на этом закончить ход. Читатель отвечал следующей репликой, а
начатая работа к тому времени была брошена. `ask_user` спрашивает посреди хода
и получает ответ квитанцией: ход продолжается с того места, где встал.

Отчитаться. Читатель видит шаги, и до сих пор их формулировал не агент, а
сводка инструмента: «поиск: 5 материалов». Когда агент делает что-то, чего
инструментом не описать — например, обдумывает план, — в панели была тишина.
`report_step` кладёт туда строку своими словами; отдельной механики для этого
не нужно, сводка инструмента и есть то, что уходит в поток.

Записать. Заметка — это запись в аккаунт, а значит только с подтверждения
(§9). Пишет её браузер в сессии читателя, а не сервер за него: заметка
принадлежит человеку, и появляться она должна оттого, что он согласился.
Действовать от имени читателя агенту запрещено, и обходить это через «ну он же
попросил» нельзя.
"""

from typing import Any, ClassVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.commands import (
    MAX_NOTE_CHARS,
    MAX_OPTIONS,
    AskUserCommand,
    LeoCommand,
    RecordNoteCommand,
)
from app.features.leo.i18n import Phrase
from app.features.leo.language import fits_line
from app.features.leo.page import PageContext
from app.features.leo.tools import ClientTool, Tool, ToolResult
from app.shared.enums import Locale

# Сколько букв показывать читателю в шаге. Строка в панели, а не абзац:
# длинный отчёт о работе — это не отчёт, а вторая копия ответа.
MAX_STEP_CHARS = 120

# Меньше двух вариантов — это не вопрос, а утверждение с кнопкой.
MIN_OPTIONS = 2


class AskUserTool(ClientTool):
    """Вопрос читателю посреди хода."""

    name = "ask_user"
    running_label = Phrase("Спрашиваю…", "Asking…")
    description = Phrase(
        "Спросить читателя и дождаться ответа, не прерывая работы. Это "
        "единственный законный способ переспросить. Бери его, когда развилка "
        "меняет результат и угадывать нельзя: какой из двух блоков решать, "
        "какой год брать за основу. Не бери, чтобы переложить на читателя то, "
        "что видно на странице или проверяется запуском. Вопрос и варианты — "
        "на языке читателя.",
        "Ask the reader and wait for the answer without stopping the work. It is the "
        "only legitimate way to ask again. Use it when a fork changes the result and "
        "cannot be guessed: which of two blocks to solve, which year to take as the "
        "base. Do not use it to hand the reader what the page already shows or a run "
        "would settle. Write the question and the options in English.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "question": {
                "type": "string",
                "description": Phrase("Вопрос одной фразой", "The question in one sentence"),
            },
            "options": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 2,
                "maxItems": MAX_OPTIONS,
                "description": Phrase(
                    "Варианты ответа: выбрать проще, чем формулировать",
                    "Answer options: choosing is easier than wording",
                ),
            },
        },
        "required": ["question", "options"],
    }

    def build(
        self,
        page: PageContext | None,  # noqa: ARG002 — вопрос читателю не зависит от страницы
        arguments: dict[str, Any],
    ) -> LeoCommand | ToolResult:
        """Собирает вопрос с вариантами."""
        question = str(arguments.get("question", "")).strip()
        if not question:
            return self.refuse(
                Phrase(
                    "Вопрос пустой — спрашивать нечего.", "The question is empty — nothing to ask."
                ),
                Phrase("пустой вопрос", "empty question"),
            )

        raw = arguments.get("options")
        given = raw if isinstance(raw, list) else []
        # Дубликаты убираются с сохранением порядка: два одинаковых варианта —
        # это не выбор, а вопрос, на который нельзя ответить по-разному.
        options = list(dict.fromkeys(text for item in given if (text := str(item).strip())))
        if len(options) < MIN_OPTIONS:
            return self.refuse(
                Phrase(
                    "Вопрос без выбора — это не вопрос: дай хотя бы два разных варианта.",
                    "A question without a choice is not a question: give at least two options.",
                ),
                Phrase("вопрос без вариантов", "question without options"),
            )
        # Вопрос и варианты читатель видит как есть: на чужом языке их не
        # показывают, а модели говорят, на каком надо.
        if not fits_line(" ".join([question, *options]), self.locale):
            return self.refuse(
                Phrase(
                    "Вопрос не по-русски — читатель его не увидит. Спроси по-русски.",
                    "The question is not in English — the reader will not see it. Ask in English.",
                ),
                Phrase("вопрос не на языке читателя", "question not in the reader's language"),
            )
        return AskUserCommand(question=question, options=options[:MAX_OPTIONS])


class ReportStepTool(Tool):
    """Строка о том, чем агент занят, — в панель читателя."""

    name = "report_step"
    running_label = Phrase("…", "…")
    description = Phrase(
        "Сказать читателю одной строкой, что ты сейчас делаешь. Нужен там, где "
        "работа не описывается инструментом: обдумал план, выбрал подход, "
        "решил переписать иначе. Не пересказывай этим ответ и не отчитывайся о "
        "том, что и так видно шагами инструментов. Строка — по-русски.",
        "Tell the reader in one line what you are doing now. Needed where the work is "
        "not described by a tool: you thought the plan through, chose an approach, "
        "decided to rewrite it differently. Do not retell the answer with it and do not "
        "report what the tool steps already show. Write the line in English.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": Phrase("Одна строка, не абзац", "One line, not a paragraph"),
            },
        },
        "required": ["text"],
    }

    async def run(
        self,
        session: AsyncSession,  # noqa: ARG002 — шаг никуда не пишется, кроме потока
        arguments: dict[str, Any],
    ) -> ToolResult:
        """Кладёт строку в поток шагов.

        Ничего не делает сверх этого — и не должен: сводка инструмента и есть
        то, что читатель видит в панели, а отдельного канала для отчёта
        заводить незачем.
        """
        text = " ".join(str(arguments.get("text", "")).split())
        if not text:
            return self.refuse(
                Phrase(
                    "Пустой шаг показывать нечего.", "There is nothing to show in an empty step."
                ),
                Phrase("пустой шаг", "empty step"),
            )
        # Строка уходит читателю как есть. Написанная не на его языке — это
        # чужой язык в панели, и показывать её нельзя; модели говорится, почему.
        if not fits_line(text, self.locale):
            return self.refuse(
                Phrase(
                    "Строка не по-русски — читатель её не увидит. Пиши шаги по-русски.",
                    "The line is not in English — the reader will not see it. "
                    "Write steps in English.",
                ),
                Phrase("…", "…"),
            )
        return ToolResult(
            self.say(Phrase("Читатель это видит.", "The reader sees this.")),
            text[:MAX_STEP_CHARS],
            [],
        )


class RecordNoteTool(ClientTool):
    """Сохранение фрагмента в заметки читателя."""

    name = "record_note"
    running_label = Phrase("Прошу разрешения…", "Asking for permission…")
    description = Phrase(
        "Сохранить фрагмент в заметки читателя. Это запись в его аккаунт: "
        "интерфейс спросит подтверждения, и читатель вправе отказать. "
        "Предлагай, когда он сам просит запомнить или сохранить, а не по "
        "своему усмотрению — заметки принадлежат ему.",
        "Save a fragment to the reader's notes. It is a write to their account: the "
        "interface asks for confirmation and the reader may refuse. Offer it when they "
        "ask to remember or save something themselves, not at your own discretion — "
        "the notes belong to them.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": Phrase("Что сохранить", "What to save")},
            "comment": {
                "type": "string",
                "description": Phrase(
                    "Пояснение к заметке, если нужно", "A comment on the note, if needed"
                ),
            },
        },
        "required": ["text"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает запись в заметки."""
        # Заметка привязана к материалу: без него запись некуда положить, и
        # выяснится это здесь, а не после того, как читатель согласится.
        if page is None or page.article_slug is None:
            return self.refuse(
                Phrase(
                    "Заметки привязаны к материалу, а здесь материала нет.",
                    "Notes are attached to a post, and there is no post here.",
                ),
                Phrase("это не страница материала", "not a post page"),
            )

        text = str(arguments.get("text", "")).strip()
        if not text:
            return self.refuse(
                Phrase(
                    "Пустую заметку сохранять незачем.", "There is no point saving an empty note."
                ),
                Phrase("пустая заметка", "empty note"),
            )
        if len(text) > MAX_NOTE_CHARS:
            return self.refuse(
                Phrase(
                    "Заметка длиннее {limit} символов — столько не примут.",
                    "The note is longer than {limit} characters — it will not be accepted.",
                ),
                Phrase("слишком длинная заметка", "note too long"),
                limit=MAX_NOTE_CHARS,
            )

        comment = str(arguments.get("comment", "")).strip() or None
        return RecordNoteCommand(text=text, comment=comment)


def build_dialogue_tools(locale: Locale) -> dict[str, ClientTool]:
    """Инструменты разговора, которые исполняет браузер."""
    tools: list[ClientTool] = [AskUserTool(locale), RecordNoteTool(locale)]
    return {tool.name: tool for tool in tools}


def build_report_tools(locale: Locale) -> dict[str, Tool]:
    """Отчёт о работе: исполняется на сервере и виден читателем шагом."""
    return {ReportStepTool.name: ReportStepTool(locale)}
