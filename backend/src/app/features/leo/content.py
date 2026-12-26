"""Инструменты обучения: задания по теме и связь ошибки с материалом.

Три вещи, которых агенту не хватало, чтобы вести читателя, а не только
отвечать. Найти задание по теме — теперь есть где искать, задания живут в
базе. Прочитать один раздел статьи вместо всей — двенадцать тысяч знаков в
окне вытесняют и вопрос, и историю. И связать трейсбек с материалом блога:
объяснить ошибку модель умеет и сама, а вот показать, где про это написано,
может только поиск по материалам.

Трейсбек — плохой поисковый запрос: в нём пути, номера строк и рамка Python.
Поэтому из него сначала вынимается то, по чему вообще имеет смысл искать.
"""

import re
from typing import Any, ClassVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo import labels
from app.features.leo.blog_tools import NO_SUCH_POST, NO_SUCH_POST_STEP, SLUG_FIELD
from app.features.leo.catalogue import (
    NO_CATEGORY,
    category_name,
    cite,
    only_visible,
    visible,
)
from app.features.leo.exercises import FindExercisesTool, ReadExerciseTool
from app.features.leo.i18n import QUOTED, Phrase
from app.features.leo.tools import Tool, ToolResult
from app.features.posts.repository import PostRepository
from app.features.search.hybrid import HybridSearch
from app.shared.enums import Locale

MAX_SECTIONS = 10
MAX_SECTION_CHARS = 6_000
MAX_ERROR_HITS = 4

# Заголовок markdown: уровень и текст. По ним статья режется на разделы.
_HEADING = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)

# Класс ошибки в трейсбеке: «NameError: name 'df' is not defined».
_ERROR_CLASS = re.compile(r"^\s*([A-Z][A-Za-z0-9_]*(?:Error|Exception|Warning))\s*:", re.MULTILINE)

# Что из сообщения об ошибке годится в поисковый запрос: слова языка и имена.
# Пути, номера строк и кавычки выбрасываются — по ним в блоге ничего не найти.
_NOISE = re.compile(r'File "[^"]*", line \d+.*|\s+\^+\s*|Traceback \(most recent call last\):')


class ArticleSectionTool(Tool):
    """Один раздел материала вместо всего текста."""

    name = "get_article_section"
    running_label = Phrase("Читаю раздел…", "Reading the section…")
    needs_lookup = True
    description = Phrase(
        "Прочитать один раздел материала по заголовку, а не статью целиком. "
        "Бери его, когда нужен конкретный кусок: определение, вывод формулы, "
        "разбор примера. Целая статья вытесняет из окна и вопрос, и историю.",
        "Read one section of a post by its heading instead of the whole post. "
        "Use it when you need a specific piece: a definition, a derivation, a worked "
        "example. A whole post pushes both the question and the history out of the window.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "slug": SLUG_FIELD,
            "heading": {
                "type": "string",
                "description": Phrase(
                    "Заголовок раздела или его часть", "Section heading or part of it"
                ),
            },
        },
        "required": ["slug", "heading"],
    }

    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Находит раздел по заголовку и отдаёт его текст."""
        slug = str(arguments.get("slug", "")).strip()
        heading = str(arguments.get("heading", "")).strip().lower()
        post = await PostRepository(session).get_by_slug(slug, locale=self.locale)
        # Материала без версии на языке читателя для него не существует —
        # отказ тот же, что и на несуществующий слаг.
        translation = visible(post, self.locale) if post is not None else None
        if post is None or translation is None:
            return self.refuse(NO_SUCH_POST, NO_SUCH_POST_STEP, slug=slug)

        sections = split_sections(translation.body_md, self.locale)
        found = next((body for title, body in sections if heading in title.lower()), None)
        if found is None:
            titles = ", ".join(self.say(QUOTED, text=title) for title, _ in sections[:MAX_SECTIONS])
            return self.refuse(
                Phrase(
                    "Раздела «{heading}» в материале нет. Есть: {titles}.",
                    'The post has no section "{heading}". There are: {titles}.',
                ),
                Phrase("«{heading}» — такого раздела нет", '"{heading}" — no such section'),
                heading=heading,
                titles=titles or "—",
            )

        category = category_name(post, self.locale)
        summary = Phrase("«{heading}» из «{title}»", '"{heading}" from "{title}"')
        return ToolResult(
            found[:MAX_SECTION_CHARS],
            self.say(summary, heading=heading, title=translation.title),
            [cite(translation, category)],
        )


class ExplainErrorTool(Tool):
    """Связь ошибки с материалом блога."""

    name = "explain_error_from_materials"
    running_label = Phrase("Ищу разбор ошибки…", "Looking for a write-up of the error…")
    description = Phrase(
        "Найти в блоге материал, объясняющий эту ошибку. Передавай трейсбек "
        "как есть — запрос будет собран из него. Саму причину объясняй сам: "
        "инструмент показывает, где про это написано, а не что произошло.",
        "Find a blog post that explains this error. Pass the traceback as is — the "
        "query is built from it. Explain the cause yourself: the tool shows where it "
        "is written about, not what happened.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "traceback": {
                "type": "string",
                "description": Phrase("Текст ошибки целиком", "The full error text"),
            },
        },
        "required": ["traceback"],
    }

    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Собирает запрос из трейсбека и ищет по материалам."""
        raw = str(arguments.get("traceback", ""))
        query = query_from(raw)
        if not query:
            return self.refuse(
                Phrase(
                    "В присланном тексте нет ничего, по чему можно искать.",
                    "There is nothing in this text to search by.",
                ),
                Phrase("в тексте не за что зацепиться", "nothing to search by"),
            )

        outcome = await HybridSearch(session).search(query, self.locale, MAX_ERROR_HITS)
        hits = only_visible(outcome.response.hits, self.locale)
        klass = error_class(raw)
        head = (
            self.say(Phrase("Класс ошибки: {klass}.", "Error class: {klass}."), klass=klass)
            if klass
            else ""
        )
        if not hits:
            missing = Phrase(
                "В блоге разбора этой ошибки нет — объясни причину сам.",
                "The blog has no write-up of this error — explain the cause yourself.",
            )
            return ToolResult(
                f"{head} {self.say(missing)}".strip(),
                self.say(Phrase("«{query}» — разбора нет", '"{query}" — no write-up'), query=query),
                [],
            )

        lines = [head] if head else []
        citations: list[dict[str, str]] = []
        for hit in hits:
            card = hit.post
            category = card.category.name if card.category else NO_CATEGORY[self.locale]
            lines.append(f"- {card.title} [slug={card.slug}]\n  {hit.snippet}")
            citations.append({"slug": card.slug, "title": card.title, "meta": category})
        found = labels.posts(len(hits), self.locale)
        summary = Phrase("«{query}» — {found}", '"{query}" — {found}')
        return ToolResult("\n".join(lines), self.say(summary, query=query, found=found), citations)


INTRODUCTION = Phrase("вступление", "introduction")


def split_sections(body: str, locale: Locale) -> list[tuple[str, str]]:
    """Режет текст на разделы по заголовкам markdown.

    Текст до первого заголовка отдаётся под именем «вступление» на языке
    читателя: это лид статьи, и спросить его по заголовку иначе было бы нельзя.
    """
    intro = INTRODUCTION(locale)
    marks = list(_HEADING.finditer(body))
    if not marks:
        return [(intro, body)]

    sections: list[tuple[str, str]] = []
    lead = body[: marks[0].start()].strip()
    if lead:
        sections.append((intro, lead))
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(body)
        sections.append((mark.group(2).strip(), body[mark.end() : end].strip()))
    return sections


def error_class(traceback: str) -> str | None:
    """Класс ошибки из трейсбека, если он там есть."""
    found = _ERROR_CLASS.findall(traceback)
    return found[-1] if found else None


def query_from(traceback: str) -> str:
    """Поисковый запрос из трейсбека.

    Ищется класс ошибки — ровно то, что человек и вбил бы в поиск по блогу.
    Всё сообщение целиком туда не годится: в нём имена переменных читателя,
    которых в материалах нет и быть не может, и поиск по ним не находит
    ничего. Рамка Python не годится тем более: пути и номера строк.

    Если класса нет вовсе — прислали не трейсбек, а что-то своими словами, —
    берётся последняя содержательная строка.
    """
    lines = [line.strip() for line in traceback.splitlines() if line.strip()]
    named = [_ERROR_CLASS.match(line) for line in lines]
    found = [match.group(1) for match in named if match is not None]
    if found:
        return found[-1]

    meaningful = [line for line in lines if not _NOISE.search(line)]
    return meaningful[-1][:200] if meaningful else ""


def build_content_tools(locale: Locale) -> dict[str, Tool]:
    """Инструменты обучения: задания и связь ошибки с материалом."""
    tools: list[Tool] = [
        FindExercisesTool(locale),
        ReadExerciseTool(locale),
        ArticleSectionTool(locale),
        ExplainErrorTool(locale),
    ]
    return {tool.name: tool for tool in tools}
