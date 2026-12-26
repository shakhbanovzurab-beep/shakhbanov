"""Внутренние ссылки в тексте материала не пересекают языковую границу.

Английская версия, ссылающаяся на `/blog/<русский слаг>`, уводит английского
читателя на русскую страницу; русская, ссылающаяся на `/en/...`, — наоборот.
Ни страница, ни фронтенд этого не поправят: ссылка в теле статьи попадает в
HTML как есть. Поэтому граница проверяется до публикации, по исходнику
(STRATEGY T-60, G-05, G-17).
"""

import re
from typing import Final
from urllib.parse import urlsplit

from app.core.config import settings
from app.features.posts.md_files import Article
from app.shared.enums import Locale

# Адрес ссылки в Markdown `[текст](адрес)` и в HTML `href="адрес"`.
_TARGETS: Final = re.compile(r"\]\(\s*<?([^)\s>]+)|href\s*=\s*[\"']([^\"']+)[\"']")

# Разделы, у которых есть языковые версии. Ссылки на файлы, картинки и
# служебные адреса языка не несут, и проверять их незачем.
_LOCALIZED: Final = re.compile(r"^/(?:blog|news|category|tag|series|author)(?:/|$)")
_ENGLISH: Final = re.compile(r"^/en(?:/|$)")


def _site_path(target: str) -> str | None:
    """Путь внутри сайта или `None` для чужого адреса и якоря."""
    if target.startswith("/") and not target.startswith("//"):
        return urlsplit(target).path
    parts = urlsplit(target)
    if parts.scheme in {"http", "https"} and parts.netloc == urlsplit(settings.site_url).netloc:
        return parts.path or "/"
    return None


def _crosses(path: str, locale: Locale) -> bool:
    """Ведёт ли путь в другую языковую версию."""
    english = bool(_ENGLISH.match(path))
    if locale == Locale.RU:
        return english
    return not english and bool(_LOCALIZED.match(path))


def link_problems(article: Article) -> list[str]:
    """Ссылки текста, ведущие в другую языковую версию сайта."""
    found = []
    for match in _TARGETS.finditer(article.body):
        target = match.group(1) or match.group(2)
        path = _site_path(target)
        if path is not None and _crosses(path, article.locale):
            found.append(
                f"{article.path.name}: ссылка «{target}» ведёт в другую языковую версию — "
                "ссылайтесь на версию своего языка",
            )
    return found
