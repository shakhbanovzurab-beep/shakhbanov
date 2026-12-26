"""Инструменты, которые ведут читателя: переход, открытие материала, фокус на блоке.

Перейти и подсветить умеет только браузер — это `ClientTool`, и работа его
заканчивается квитанцией оттуда. Но куда вести, решает сервер: маршрут и слаг
назвала модель, а модель не знает, что у английской версии свой префикс и
свои слаги. Поэтому переход и открытие материала сверяются с каталогом до
команды — тем же кодом, что и ссылки в ответе (`links.py`). Материала, которого
в версии читателя нет, для него не существует: команда не уходит, отказ тот
же, что у несуществующего слага.
"""

from typing import Any, ClassVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.blog_tools import NO_SUCH_POST, NO_SUCH_POST_STEP, SLUG_FIELD
from app.features.leo.commands import (
    FocusBlockCommand,
    LeoCommand,
    NavigateCommand,
    OpenArticleCommand,
)
from app.features.leo.i18n import Phrase
from app.features.leo.links import localized_route, own_slug, post_route
from app.features.leo.page import PageContext
from app.features.leo.targets import BLOCK_FIELD, missing_block
from app.features.leo.tools import ClientTool, ToolResult
from app.shared.enums import Locale

_POST_SECTIONS = ("blog", "news")
# Маршрут материала — это раздел и слаг: `/blog/{slug}`.
_SECTION_AND_SLUG = 2


class NavigateTool(ClientTool):
    """Переход по маршруту сайта."""

    name = "navigate"
    running_label = Phrase("Перехожу…", "Navigating…")
    vets_catalogue = True
    description = Phrase(
        "Перевести читателя на другую страницу сайта по маршруту, например /lab "
        "или /blog. Только маршруты этого сайта.",
        "Take the reader to another page of the site by route, for example /lab or /blog. "
        "Only routes of this site.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "route": {
                "type": "string",
                "description": Phrase("Маршрут, начиная с /", "Route, starting with /"),
            },
        },
        "required": ["route"],
    }

    async def vet(
        self, session: AsyncSession, arguments: dict[str, Any]
    ) -> dict[str, Any] | ToolResult:
        """Переводит маршрут в версию читателя; материал сверяет с каталогом."""
        route = str(arguments.get("route", "")).strip()
        if not route.startswith("/") or " " in route:
            return arguments
        path = localized_route(route, Locale.RU).split("?", 1)[0].split("#", 1)[0]
        parts = path.strip("/").split("/")
        if len(parts) == _SECTION_AND_SLUG and parts[0] in _POST_SECTIONS:
            slug = await own_slug(session, parts[1], self.locale)
            if slug is None:
                return self.refuse(NO_SUCH_POST, NO_SUCH_POST_STEP, slug=parts[1])
            return {**arguments, "route": post_route(parts[0], slug, self.locale)}
        return {**arguments, "route": localized_route(route, self.locale)}

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает переход или отказывает на чужом адресе."""
        del page
        route = str(arguments.get("route", "")).strip()
        if not route.startswith("/") or " " in route:
            return self.refuse(
                Phrase(
                    "«{route}» — не маршрут этого сайта. Переход не сделан.",
                    '"{route}" is not a route of this site. No navigation was made.',
                ),
                Phrase("{route} — это не адрес сайта", "{route} is not a site address"),
                route=route,
            )
        return NavigateCommand(route=localized_route(route, self.locale))


class OpenArticleTool(ClientTool):
    """Открытие материала блога."""

    name = "open_article"
    running_label = Phrase("Открываю материал…", "Opening the post…")
    needs_lookup = True
    vets_catalogue = True
    description = Phrase(
        "Открыть материал блога по слагу. Используй после search_blog, когда "
        "читателя нужно привести к найденному, а не просто дать ссылку.",
        "Open a blog post by slug. Use it after search_blog when the reader should be "
        "taken to what was found rather than just given a link.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"slug": SLUG_FIELD},
        "required": ["slug"],
    }

    async def vet(
        self, session: AsyncSession, arguments: dict[str, Any]
    ) -> dict[str, Any] | ToolResult:
        """Сверяет слаг с каталогом так же, как `read_article`.

        Слаг другой версии того же материала заменяется слагом версии
        читателя; материала без версии читателя нет — отказ тот же, что у
        несуществующего слага.
        """
        slug = str(arguments.get("slug", "")).strip()
        if not slug:
            return arguments
        own = await own_slug(session, slug, self.locale)
        if own is None:
            return self.refuse(NO_SUCH_POST, NO_SUCH_POST_STEP, slug=slug)
        return {**arguments, "slug": own}

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает открытие материала."""
        del page
        slug = str(arguments.get("slug", "")).strip()
        if not slug:
            return self.refuse(
                Phrase("Слаг материала не назван.", "No post slug was given."),
                Phrase("материал не назван", "no post named"),
            )
        return OpenArticleCommand(slug=slug)


class FocusBlockTool(ClientTool):
    """Подсветка блока на странице."""

    name = "focus_block"
    running_label = Phrase("Показываю блок…", "Showing the block…")
    description = Phrase(
        "Показать читателю блок на странице и сделать его текущим. "
        "Полезно, когда речь пошла о конкретном задании.",
        "Show the reader a block on the page and make it the current one. Useful when the "
        "conversation turns to a specific exercise.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"block_id": BLOCK_FIELD},
        "required": ["block_id"],
    }

    def build(self, page: PageContext | None, arguments: dict[str, Any]) -> LeoCommand | ToolResult:
        """Собирает подсветку или отказывает, не беспокоя браузер."""
        block_id = str(arguments.get("block_id", "")).strip()
        if not block_id:
            return self.refuse(
                Phrase("Блок не назван.", "No block was named."),
                Phrase("блок не назван", "no block named"),
            )
        # Несуществующий блок незачем отправлять на ту сторону, чтобы услышать
        # оттуда то же самое: снимок страницы уже здесь.
        if page is not None and page.block(block_id) is None:
            return missing_block(page, block_id, self.locale)
        return FocusBlockCommand(block_id=block_id)


def build_client_tools(locale: Locale) -> dict[str, ClientTool]:
    """Инструменты, которые исполняет браузер и которые ведут читателя."""
    tools: list[ClientTool] = [
        NavigateTool(locale),
        OpenArticleTool(locale),
        FocusBlockTool(locale),
    ]
    return {tool.name: tool for tool in tools}
