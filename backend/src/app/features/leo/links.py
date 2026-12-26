"""Ссылки Leo — только на свою языковую версию сайта.

Адрес принадлежит языковой версии, а не материалу: у русской статьи свой
слаг, у английской — свой, и английский маршрут живёт под `/en`. Модель
этого не знает и знать не обязана: она пишет слаг, который видела в выдаче,
вспомнила или сочинила, и маршрут, который кажется ей правильным. Поэтому
каждая внутренняя ссылка готового ответа сверяется с каталогом здесь, в коде:

- ссылка на материал, у которого есть версия на языке читателя, переписывается
  на адрес этой версии — даже если модель назвала слаг другой;
- ссылка на материал, которого в версии читателя нет, снимается, а текст
  ссылки остаётся: вести туда читателя нельзя, но и обрывать фразу незачем;
- прочие внутренние адреса получают префикс своей версии: `/lab` на
  английской странице — это `/en/lab`.

Тем же сверяются слаг в подписи цитаты (`slug=…`) и маршруты, по которым
агент ведёт читателя командой браузеру.
"""

import re
from collections.abc import Iterable
from typing import Final
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.leo.catalogue import visible
from app.features.posts.repository import PostRepository
from app.shared.enums import Locale

EN_PREFIX: Final = "/en"

_HOST = re.escape(urlparse(settings.site_url).hostname or "shakhbanov.org")
# Свой сайт и его поддомены: тестовый стенд, www.
_ORIGIN = rf"https?://(?:[\w-]+\.)*{_HOST}"
_TAIL = r"[^\s)\]>\"'`]*"
# Маршрут материала: необязательный префикс версии, раздел и слаг.
_POST = re.compile(r"(?P<en>/en)?/(?P<section>blog|news)/(?P<slug>[\w-]+)/?(?P<rest>[?#]\S*)?")
_ABSOLUTE = re.compile(rf"(?P<origin>{_ORIGIN})(?P<path>/{_TAIL})?")
# Одна регулярка на все виды ссылок, чтобы каждое место ответа разбиралось
# ровно один раз: переписанная ссылка не должна попасть под разбор повторно.
_TOKEN = re.compile(
    r"\[(?P<label>[^\]\n]*)\]\((?P<target>[^)\s]+)\)"
    rf"|(?P<url>{_ORIGIN}(?:/{_TAIL})?)"
    r"|(?<![\w/.\-])(?P<route>(?:/en)?/(?:blog|news)/[\w-]+/?)"
    r"|(?P<attr>,?\s*slug=(?P<attr_slug>[\w-]+))",
)

Resolved = dict[str, str | None]


def route_locale(route: str) -> Locale:
    """Языковая версия, которой принадлежит маршрут сайта."""
    path = route.split("?", 1)[0].split("#", 1)[0]
    return Locale.EN if path == EN_PREFIX or path.startswith(f"{EN_PREFIX}/") else Locale.RU


def localized_route(route: str, locale: Locale) -> str:
    """Тот же маршрут в языковой версии читателя."""
    bare = route
    if route_locale(route) == Locale.EN:
        bare = route[len(EN_PREFIX) :] or "/"
    if not bare.startswith(("/", "?", "#")):
        bare = f"/{bare}"
    if locale == Locale.RU:
        return bare
    return EN_PREFIX if bare == "/" else f"{EN_PREFIX}{bare}"


def post_route(section: str, slug: str, locale: Locale) -> str:
    """Адрес материала в версии читателя."""
    return localized_route(f"/{section}/{slug}", locale)


async def own_slug(session: AsyncSession, slug: str, locale: Locale) -> str | None:
    """Слаг версии читателя для материала, названного любым своим слагом.

    `None` — для этого читателя такого материала нет: ни под этим адресом,
    ни под адресом другой версии.
    """
    post = await PostRepository(session).get_by_slug(slug, locale=locale)
    translation = visible(post, locale) if post is not None else None
    return translation.slug if translation is not None else None


async def resolve(session: AsyncSession, slugs: Iterable[str], locale: Locale) -> Resolved:
    """Слаги версии читателя для всех названных слагов разом."""
    resolved: Resolved = {}
    for slug in dict.fromkeys(slugs):
        resolved[slug] = await own_slug(session, slug, locale)
    return resolved


def _slugs(text: str) -> list[str]:
    """Все слаги материалов, которые упоминает текст."""
    found: list[str] = []
    for match in _TOKEN.finditer(text):
        if match["attr_slug"]:
            found.append(match["attr_slug"])
            continue
        address = match["target"] or match["url"] or match["route"] or ""
        post = _POST.search(urlparse(address).path or address)
        if post is not None:
            found.append(post["slug"])
    return found


def _target(address: str, resolved: Resolved, locale: Locale) -> str | None:
    """Адрес в версии читателя; `None` — вести туда читателя нельзя."""
    absolute = _ABSOLUTE.fullmatch(address)
    if absolute is not None:
        origin, path = absolute["origin"], absolute["path"] or "/"
    elif address.startswith("/") and not address.startswith("//"):
        origin, path = "", address
    else:
        return address
    post = _POST.fullmatch(path)
    if post is None:
        return origin + localized_route(path, locale)
    slug = resolved.get(post["slug"])
    if slug is None:
        return None
    return origin + post_route(post["section"], slug, locale) + (post["rest"] or "")


def rewrite(text: str, resolved: Resolved, locale: Locale) -> str:
    """Переписывает ссылки ответа по уже сверенным слагам."""

    def replace(match: re.Match[str]) -> str:
        if match["attr"]:
            slug = resolved.get(match["attr_slug"])
            if slug is None:
                return ""
            return match["attr"].replace(match["attr_slug"], slug)
        if match["target"] is not None:
            target = _target(match["target"], resolved, locale)
            return match["label"] if target is None else f"[{match['label']}]({target})"
        target = _target(match["url"] or match["route"], resolved, locale)
        return target or ""

    return _TOKEN.sub(replace, text)


# Хвост недописанного текста, который может оказаться ссылкой: незакрытая
# ссылка markdown, начатый адрес, начатый маршрут, начатый `slug=`.
_PARTIAL = re.compile(
    r"(\[[^\]\n]*(?:\]\([^)\s]*)?|https?:\S*|(?<![\w/.\-])/\S*|,?\s*slug=\S*|(?:,\s*|\s+)s(?:l(?:u(?:g)?)?)?)\Z",
)


def masked(text: str) -> str:
    """Текст для показа по ходу генерации: без внутренних ссылок.

    Пока модель пишет, сверить слаг с каталогом нечем — ответ не дописан. И
    показывать ссылку, которую сверка потом перепишет или снимет, нельзя:
    она кликабельна уже сейчас. Поэтому живой текст идёт без них — ссылка
    становится своим текстом, адрес и `slug=` пропадают, а недописанный хвост,
    который может оказаться ссылкой, придерживается. Ссылки, сверенные с
    каталогом, приезжают итоговыми блоками.
    """
    cut = _PARTIAL.search(text)
    body = text[: cut.start()] if cut is not None else text

    def replace(match: re.Match[str]) -> str:
        if match["target"] is None:
            return ""
        internal = _ABSOLUTE.fullmatch(match["target"]) or match["target"].startswith("/")
        return match["label"] if internal else match[0]

    return _TOKEN.sub(replace, body)


async def own_links(session: AsyncSession, text: str, locale: Locale) -> str:
    """Ответ, в котором все внутренние ссылки ведут в версию читателя."""
    slugs = _slugs(text)
    if not slugs and "](" not in text and "://" not in text:
        return text
    return rewrite(text, await resolve(session, slugs, locale), locale)
