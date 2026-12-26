"""Инструменты блога: поиск и чтение статьи — чем агент добывает факты.

Каждый исполняется на сервере и получает сессию базы в момент вызова: модель
вправе попросить несколько инструментов сразу, а одна AsyncSession
одновременных операций не выдерживает. Серии и рекомендации живут рядом, в
`reading_tools.py`; набор собирается здесь."""

from typing import Any, ClassVar
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo import labels
from app.features.leo.catalogue import (
    NO_CATEGORY,
    category_name,
    cite,
    only_visible,
    visible,
)
from app.features.leo.i18n import QUOTED, Phrase
from app.features.leo.reading_tools import ListSeriesTool, RecommendTool
from app.features.leo.tools import Tool, ToolResult
from app.features.posts.repository import PostRepository
from app.features.search.hybrid import HybridSearch
from app.shared.enums import Locale

MAX_SEARCH_RESULTS = 8


MAX_ARTICLE_CHARS = 12_000

SLUG_FIELD: dict[str, Any] = {
    "type": "string",
    "description": Phrase("Слаг материала", "Post slug"),
}

MINUTES = Phrase("мин", "min")

NO_SUCH_POST = Phrase(
    "Материал «{slug}» не найден или не опубликован.",
    'Post "{slug}" was not found or is not published.',
)
NO_SUCH_POST_STEP = Phrase("«{slug}» — такого материала нет", '"{slug}" — no such post')


class SearchBlogTool(Tool):
    """Поиск по материалам блога."""

    name = "search_blog"
    running_label = Phrase("Ищу по блогу…", "Searching the blog…")
    description = Phrase(
        "Найти материалы блога по теме или ключевым словам. "
        "Возвращает заголовки, разделы и краткие выдержки со слагами для ссылок.",
        "Find blog posts by topic or keywords. "
        "Returns titles, sections and short excerpts with slugs for links.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": Phrase("Поисковый запрос", "Search query"),
            },
            "limit": {"type": "integer", "minimum": 1, "maximum": MAX_SEARCH_RESULTS},
        },
        "required": ["query"],
    }

    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Ищет материалы и отдаёт выдержки с указанием источника."""
        query = str(arguments.get("query", "")).strip()
        limit = min(int(arguments.get("limit", 5)), MAX_SEARCH_RESULTS)
        if not query:
            return self.refuse(
                Phrase("Пустой запрос.", "Empty query."),
                Phrase("пустой запрос", "empty query"),
            )

        # Поиск живёт в своём слайсе, инструмент лишь пересказывает выдачу
        # словами для модели. Своего запроса он не строит: прежний ILIKE по
        # заголовку и лиду не заглядывал в текст статьи вовсе, и «машинное
        # обучение» не находило ни одного материала по теме.
        outcome = await HybridSearch(session).search(query, self.locale, limit)
        # Ветви поиска фильтруют по языку сами, но выдача проходит и через
        # общий отсев: устаревший индекс не должен становиться дырой в
        # изоляции — материал, потерявший перевод, останется в индексе до
        # ближайшей переиндексации.
        hits = only_visible(outcome.response.hits, self.locale)
        if not hits:
            return self.refuse(
                Phrase(
                    "По запросу «{query}» в блоге ничего не найдено.",
                    'Nothing in the blog matches "{query}".',
                ),
                Phrase("«{query}» — ничего не нашлось", '"{query}" — nothing found'),
                query=query,
            )

        lines: list[str] = []
        citations: list[dict[str, str]] = []
        minutes = self.say(MINUTES)
        for hit in hits:
            card = hit.post
            category = card.category.name if card.category else NO_CATEGORY[self.locale]
            lines.append(
                f"- {card.title} [{category}, {card.reading_time_minutes} {minutes}, "
                f"slug={card.slug}]\n  {hit.snippet}",
            )
            citations.append({"slug": card.slug, "title": card.title, "meta": category})
        # Просадка слоя попадает в сводку трассировки: иначе аварийный режим
        # не отличить от штатной работы, и поломка тихо станет нормой.
        degraded = Phrase(" (деградация: {layers})", " (degraded: {layers})")
        note = self.say(degraded, layers=", ".join(outcome.degraded)) if outcome.degraded else ""
        found = labels.posts(len(hits), self.locale)
        return ToolResult(
            "\n".join(lines),
            self.say(Phrase("«{query}» — {found}", '"{query}" — {found}'), query=query, found=found)
            + note,
            citations,
        )


class ReadArticleTool(Tool):
    """Чтение конкретного материала целиком."""

    name = "read_article"
    running_label = Phrase("Читаю материал…", "Reading the post…")
    needs_lookup = True
    description = Phrase(
        "Прочитать материал блога целиком по его слагу. "
        "Используй после search_blog, когда нужен точный текст, код или формулы.",
        "Read a blog post in full by its slug. "
        "Use it after search_blog when you need the exact text, code or formulas.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"slug": SLUG_FIELD},
        "required": ["slug"],
    }

    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Возвращает текст материала, обрезанный до безопасной длины."""
        slug = str(arguments.get("slug", "")).strip()
        post = await PostRepository(session).get_by_slug(slug, locale=self.locale)
        # Материал без версии на языке читателя — для него тот же случай, что
        # и несуществующий слаг: ответ одинаковый, иначе отказ сам сообщал бы
        # о существовании страницы, которой читателю не видно.
        translation = visible(post, self.locale) if post is not None else None
        if post is None or translation is None:
            return self.refuse(NO_SUCH_POST, NO_SUCH_POST_STEP, slug=slug)

        body = translation.body_md[:MAX_ARTICLE_CHARS]
        category = category_name(post, self.locale)
        minutes = self.say(MINUTES)
        return ToolResult(
            f"# {translation.title}\n({category}, {post.reading_time_minutes} {minutes})\n\n{body}",
            self.say(QUOTED, text=translation.title),
            [cite(translation, category)],
        )


def build_toolbox(locale: Locale, user_id: UUID | None) -> dict[str, Tool]:
    """Собирает набор инструментов под конкретный диалог."""
    tools: list[Tool] = [
        SearchBlogTool(locale),
        ReadArticleTool(locale),
        ListSeriesTool(locale),
        RecommendTool(locale, user_id),
    ]
    return {tool.name: tool for tool in tools}
