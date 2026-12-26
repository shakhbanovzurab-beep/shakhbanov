"""Публичные адреса материалов: у каждой языковой версии свой."""

from typing import Final

from app.shared.enums import Locale

# D-09: новости живут в своём разделе `/news/{slug}`, а не среди статей.
# Раздел адреса выводится из рубрики материала — других признаков новости нет.
NEWS_CATEGORY: Final = "news"


def post_section(category_slug: str | None) -> str:
    """Раздел адреса материала: `news` у новостей, `blog` у остальных."""
    return "news" if category_slug == NEWS_CATEGORY else "blog"


def locale_prefix(locale: Locale) -> str:
    """Префикс языковой версии в адресе: русская живёт без него."""
    return "/en" if locale == Locale.EN else ""


def article_path(locale: Locale, slug: str, category_slug: str | None = None) -> str:
    """Адрес страницы материала на языке версии.

    Слаг принадлежит версии, а не материалу: опознаватель `posts.slug` в
    английском маршруте даёт 404, а без префикса уводит английского читателя
    на русскую страницу. Каждая ссылка наружу — в письме, ленте уведомлений,
    фиде — собирается здесь, из языка и слага одной и той же версии.
    Раздел — из рубрики (D-09): без неё адрес статьи, и прежняя ссылка на
    новость под `/blog` всё равно доходит до неё одним 301.
    """
    return f"{locale_prefix(locale)}/{post_section(category_slug)}/{slug}"
