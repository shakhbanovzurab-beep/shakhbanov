"""Изоляция языков: T-60, T-63, G-05, L-04 (стратегия, §5.7 и §21).

Русская версия живёт в корне, английская — под `/en` (D-04), и адрес под
`/en` существует только с английским текстом (D-05). Здесь это проверяется
по HTTP, а не по коду: русская статья, отданная под `/en`, и карточка,
уводящая с английской страницы на русский адрес, видны только в том, что
доезжает до сети.

Что считается нарушением:

* русская статья без английской версии отвечает под `/en/blog/<слаг>` чем-то,
  кроме 404; статья с переводом — чем-то, кроме 404 или одного перехода на
  адрес под `/en`;
* `/en/legal/*` и `/en/lab` отвечают не 404 (документы и витрина русские);
* страница под `/en` из карты сайта: `<html lang>` не `en`, кириллица в
  `<title>` или `<h1>`, ссылка `<a>` на внутренний адрес вне `/en` без
  объявленного `hreflang`, или ссылка на русскую статью (`/blog/…`) вообще;
* русская страница ссылается на `/en/…` без `hreflang="en"`.

Объявленный `hreflang` у ссылки — это намеренный переход на другой язык:
переключатель языка и ссылки на юридические документы, у которых одна,
русская, редакция. Альтернативы в `<link rel="alternate">` ссылками не
считаются — для того они и существуют.
"""

from __future__ import annotations

import re
import urllib.parse
from collections.abc import Callable
from http import HTTPStatus
from typing import Protocol

Fetch = Callable[..., tuple[int, dict[str, str], str]]

# Сколько страниц каждого вида обходить: обход всей карты дважды удвоил бы
# время прогона, а нарушение изоляции — свойство шаблона, а не одной статьи.
SAMPLE = 25

# Не страницы, а файлы и служебные адреса: язык у них не сегмент пути.
NOT_PAGES = ("/_next/", "/api/", "/og", "/rss.xml", "/sitemap", "/robots.txt", "/favicon")

# Русские документы и витрина: под /en их нет (D-05), как и выдуманного слага.
ALWAYS_404_UNDER_EN = (
    "/en/legal/privacy",
    "/en/legal/cookies",
    "/en/lab",
    "/en/blog/does-not-exist-xyz",
)

CYRILLIC = re.compile(r"[Ѐ-ӿ]")
ANCHOR = re.compile(r"<a\b([^>]*)>", re.IGNORECASE)
ATTR = re.compile(r'([a-zA-Z-]+)="([^"]*)"')


class Checks(Protocol):
    def check(self, ok: bool, label: str, detail: str = "") -> bool: ...


def english_enabled(fetch: Fetch, base: str) -> bool:
    """Включён ли английский: главная объявляет английскую альтернативу."""
    _, _, html = fetch(f"{base}/")
    return re.search(r'<link[^>]+hreflang="en"', html, re.IGNORECASE) is not None


def _path(base: str, href: str) -> str | None:
    """Путь внутреннего адреса страницы или None для внешнего и служебного."""
    href = href.replace("&amp;", "&")
    if href.startswith(("#", "mailto:", "tel:", "javascript:", "//")):
        return None
    parsed = urllib.parse.urlparse(urllib.parse.urljoin(f"{base}/", href))
    if parsed.netloc != urllib.parse.urlparse(base).netloc:
        return None
    if parsed.path.startswith(NOT_PAGES):
        return None
    return parsed.path or "/"


def _is_en(path: str) -> bool:
    return path == "/en" or path.startswith("/en/")


def _anchors(base: str, html: str) -> list[tuple[str, str]]:
    """Внутренние ссылки страницы: путь и объявленный `hreflang` (или "")."""
    found: list[tuple[str, str]] = []
    for raw in ANCHOR.findall(html):
        attrs = {name.lower(): value for name, value in ATTR.findall(raw)}
        path = _path(base, attrs.get("href", "#"))
        if path is not None:
            found.append((path, attrs.get("hreflang", "")))
    return found


def _english_page(fetch: Fetch, base: str, url: str, result: Checks) -> None:
    status, _, html = fetch(url)
    if status != HTTPStatus.OK:
        return
    path = urllib.parse.urlparse(url).path
    lang = re.search(r"<html[^>]*\blang=\"([^\"]*)\"", html, re.IGNORECASE)
    declared = lang.group(1) if lang else "нет"
    result.check(declared == "en", f"{path}: <html lang> не en", declared)
    title = re.search(r"<title[^>]*>(.*?)</title>", html, re.DOTALL | re.IGNORECASE)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.DOTALL | re.IGNORECASE)
    for name, node in (("title", title), ("h1", h1)):
        text = re.sub(r"<[^>]+>", "", node.group(1)) if node else ""
        result.check(not CYRILLIC.search(text), f"{path}: кириллица в <{name}>", text[:80])
    for target, hreflang in _anchors(base, html):
        if _is_en(target):
            continue
        result.check(not target.startswith("/blog/"),
                     f"{path}: ссылка на русскую статью {target}")
        result.check(hreflang == "ru",
                     f"{path}: ссылка на русский адрес {target} без hreflang")


def _russian_page(fetch: Fetch, base: str, path: str, result: Checks) -> None:
    status, _, html = fetch(f"{base}{path}")
    if status != HTTPStatus.OK:
        return
    for target, hreflang in _anchors(base, html):
        if _is_en(target):
            result.check(hreflang == "en", f"{path}: ссылка на {target} без hreflang")


def _foreign_article(fetch: Fetch, base: str, url: str, result: Checks) -> None:
    """Русская статья под `/en`: 404 без перевода, один переход на /en с ним."""
    slug = urllib.parse.urlparse(url).path.removeprefix("/blog/")
    _, _, html = fetch(url)
    translated = re.search(r'<link[^>]+hreflang="en"', html, re.IGNORECASE) is not None
    status, headers, _ = fetch(f"{base}/en/blog/{slug}")
    label = f"/en/blog/{slug}"
    if not translated:
        result.check(
            status == HTTPStatus.NOT_FOUND,
            f"{label}: русская статья под /en — ожидалась 404",
            str(status),
        )
        return
    location = _path(base, headers.get("Location", "")) or ""
    moved = status in (HTTPStatus.MOVED_PERMANENTLY, HTTPStatus.PERMANENT_REDIRECT)
    result.check(
        status == HTTPStatus.NOT_FOUND or (moved and _is_en(location)),
        f"{label}: ожидалась 404 или переход на английский адрес",
        f"{status} {location}",
    )


def check_language(fetch: Fetch, base: str, urls: list[str], result: Checks) -> None:
    """Все проверки изоляции языков. Без английской версии `/en` — 404."""
    if not english_enabled(fetch, base):
        for path in ("/en", "/en/blog"):
            status, _, _ = fetch(f"{base}{path}")
            result.check(
                status == HTTPStatus.NOT_FOUND,
                f"{path}: английский выключен — ожидалась 404",
                str(status),
            )
        return

    for path in ALWAYS_404_UNDER_EN:
        status, _, _ = fetch(f"{base}{path}")
        result.check(status == HTTPStatus.NOT_FOUND, f"{path}: ожидалась 404", str(status))

    paths = [urllib.parse.urlparse(url).path for url in urls]
    english = [url for url, path in zip(urls, paths, strict=True) if _is_en(path)]
    russian_articles = [
        url for url, path in zip(urls, paths, strict=True) if path.startswith("/blog/")
    ]

    for url in english[:SAMPLE]:
        _english_page(fetch, base, url, result)
    for url in russian_articles[:SAMPLE]:
        _foreign_article(fetch, base, url, result)
    for path in ["/", "/blog", *[urllib.parse.urlparse(u).path for u in russian_articles[:3]]]:
        _russian_page(fetch, base, path, result)
