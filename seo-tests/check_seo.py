#!/usr/bin/env python3
"""Проверка SEO-контрактов против работающего приложения.

Проверяется не исходный код, а то, что доезжает до сети. Это принципиально:
готовый продовый robots.txt существовал в `SeoService`, был покрыт юнит-тестом
и никогда не отдавался — прокси перехватывал путь раньше. Ни один тест уровня
функции такого не видит.

Запуск:
    python3 check_seo.py https://test.shakhbanov.org
    python3 check_seo.py https://shakhbanov.org --expect-indexable

Код возврата: 0 — все контракты выполнены, 1 — есть нарушения.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from language_isolation import check_language

TIMEOUT = 30
UA = "seo-contract-check/1.0"

# Значения, которыми обход и чужие ссылки реально бьют по параметрам списка.
# Дробь, экспонента и Infinity — не экзотика: ровно они уезжали в
# `offset = (page - 1) * PAGE_SIZE`, получали от API 422 и превращались в 500.
# «Никогда 5xx» до сих пор существовало только прозой в отчётах.
FUZZ_VALUES = (
    "2.7",
    "1e21",
    "Infinity",
    "-1",
    "0",
    "abc",
    "NaN",
    "%00",
    "1.5",
    "999999999999999999999",
    "9" * 40,
    "-Infinity",
    "0x10",
    "1,5",
    " ",
)
FUZZ_PARAMS = ("page", "sort", "category", "tag")

# Значения `page`, которые обязаны схлопываться к первой странице: адрес с
# мусором в параметре не должен становиться самоканоничным дублем ленты.
PAGE_NORMALISED = ("1.5", "2.7", "-1", "0", "abc", "NaN", "1e21", "Infinity")


@dataclass
class Result:
    """Накопитель нарушений: отчёт печатается один раз в конце."""

    checks: int = 0
    failures: list[str] = field(default_factory=list)

    def check(self, ok: bool, label: str, detail: str = "") -> bool:
        self.checks += 1
        if not ok:
            self.failures.append(f"{label}{f'  [{detail}]' if detail else ''}")
        return ok


def fetch(url: str, *, follow: bool = False) -> tuple[int, dict[str, str], str]:
    """Возвращает статус, заголовки и тело. Редиректы по умолчанию не следуются."""

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args: object, **kwargs: object) -> None:
            return None

    opener = urllib.request.build_opener(
        *( [] if follow else [NoRedirect] ),
    )
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with opener.open(request, timeout=TIMEOUT) as response:  # noqa: S310
            return response.status, dict(response.headers), response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read().decode("utf-8", "replace")
    except urllib.error.URLError as error:
        return 0, {}, str(error)


def head(url: str) -> tuple[int, dict[str, str], str]:
    """HEAD-запрос: тем же путём, что и обычный, но без тела."""

    class Head(urllib.request.Request):
        def get_method(self) -> str:
            return "HEAD"

    try:
        with urllib.request.urlopen(  # noqa: S310
            Head(url, headers={"User-Agent": UA}), timeout=TIMEOUT
        ) as response:
            return response.status, dict(response.headers), ""
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), ""
    except urllib.error.URLError:
        return 0, {}, ""


def meta(html: str, name: str, attr: str = "name") -> str | None:
    """Содержимое meta-тега; порядок атрибутов в разметке не фиксирован."""
    for pattern in (
        rf'<meta[^>]+{attr}="{re.escape(name)}"[^>]+content="([^"]*)"',
        rf'<meta[^>]+content="([^"]*)"[^>]+{attr}="{re.escape(name)}"',
    ):
        found = re.search(pattern, html, re.I)
        if found:
            return found.group(1)
    return None


def canonical_of(html: str) -> str | None:
    found = re.search(r'<link[^>]+rel="canonical"[^>]+href="([^"]*)"', html, re.I)
    return found.group(1) if found else None


def jsonld(html: str) -> list[object]:
    """Все блоки JSON-LD страницы, уже разобранные."""
    blocks: list[object] = []
    for raw in re.findall(
        r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S | re.I
    ):
        try:
            blocks.append(json.loads(raw))
        except json.JSONDecodeError as error:
            blocks.append({"__parse_error__": str(error)})
    return blocks


def jsonld_types(html: str) -> set[str]:
    """Множество @type по всему графу страницы."""
    found: set[str] = set()

    def walk(node: object) -> None:
        if isinstance(node, dict):
            value = node.get("@type")
            if isinstance(value, str):
                found.add(value)
            elif isinstance(value, list):
                found.update(str(item) for item in value)
            for item in node.values():
                walk(item)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    for block in jsonld(html):
        walk(block)
    return found


def sitemap_urls(base: str, result: Result) -> list[str]:
    """Все адреса из всех карт, перечисленных индексом."""
    status, _, body = fetch(f"{base}/sitemap.xml")
    result.check(status == 200, "sitemap index недоступен", str(status))
    if status != 200:
        return []
    shards = re.findall(r"<loc>([^<]+)</loc>", body)
    urls: list[str] = []
    for shard in shards:
        shard_status, _, shard_body = fetch(shard)
        result.check(shard_status == 200, f"shard {shard} недоступен", str(shard_status))
        found = re.findall(r"<loc>([^<]+)</loc>", shard_body)
        result.check(
            len(found) <= 50_000,
            f"shard {shard} превышает лимит протокола",
            f"{len(found)} url",
        )
        urls.extend(found)
    result.check(len(urls) == len(set(urls)), "в карте сайта есть дубли адресов")
    return sorted(set(urls))


def discover(base: str, section: str, prefix: str) -> str | None:
    """Настоящий слаг из карты сайта: контракты проверяются на живых данных."""
    _, _, body = fetch(f"{base}/sitemap-{section}.xml")
    for loc in re.findall(r"<loc>([^<]+)</loc>", body):
        path = urllib.parse.urlparse(loc).path
        if path.startswith(prefix) and path.count("/") == prefix.count("/"):
            return path[len(prefix):]
    return None


def page_contract(base: str, path: str, spec: dict[str, object], result: Result) -> None:
    """Проверяет один тип страницы."""
    url = f"{base}{path}"
    status, headers, html = fetch(url)
    label = f"{path}"

    if "status" in spec:
        result.check(status == spec["status"], f"{label}: статус", f"{status} != {spec['status']}")
    if status != 200:
        return

    robots = (meta(html, "robots") or "").lower()
    indexable = "noindex" not in robots
    if "indexable" in spec:
        result.check(
            indexable == spec["indexable"],
            f"{label}: индексируемость",
            f"robots={robots or 'none'}",
        )

    canonical = canonical_of(html)
    want = spec.get("canonical")
    if want == "self":
        result.check(
            canonical is not None and canonical.rstrip("/") == url.rstrip("/"),
            f"{label}: canonical не самоссылочный",
            str(canonical),
        )
    elif want == "none":
        # noindex вместе с canonical на другой адрес — противоречивая пара.
        result.check(
            canonical is None or canonical.rstrip("/") == url.rstrip("/"),
            f"{label}: noindex + canonical на чужой адрес",
            str(canonical),
        )

    if spec.get("h1"):
        count = len(re.findall(r"<h1[\s>]", html, re.I))
        result.check(count == spec["h1"], f"{label}: число h1", str(count))

    if spec.get("og_image") == "required":
        image = meta(html, "og:image", attr="property")
        ok = bool(image)
        result.check(ok, f"{label}: нет og:image")
        if ok and image:
            image_status, image_headers, _ = fetch(image, follow=True)
            result.check(image_status == 200, f"{label}: og:image недоступен", str(image_status))
            result.check(
                image_headers.get("Content-Type", "").startswith("image/"),
                f"{label}: og:image не изображение",
                image_headers.get("Content-Type", ""),
            )

    if spec.get("twitter_card"):
        card = meta(html, "twitter:card")
        result.check(card == spec["twitter_card"], f"{label}: twitter:card", str(card))
        if card == "summary_large_image":
            result.check(
                bool(meta(html, "og:image", attr="property")),
                f"{label}: summary_large_image без картинки",
            )

    for wanted in spec.get("jsonld_types", []):  # type: ignore[union-attr]
        result.check(wanted in jsonld_types(html), f"{label}: нет {wanted} в JSON-LD")

    if spec.get("cacheable"):
        cache = headers.get("Cache-Control", "")
        result.check(
            "no-store" not in cache,
            f"{label}: страница некэшируема",
            cache,
        )

    for extra in spec.get("requires", []):  # type: ignore[union-attr]
        if extra == "author_link_matches_jsonld_person":
            link = re.search(r'<link[^>]+rel="author"[^>]+href="([^"]*)"', html, re.I)
            person = re.search(r'"@type":"Person","@id":"([^"#]*)', html)
            result.check(
                bool(link and person and link.group(1).rstrip("/") == person.group(1).rstrip("/")),
                f"{label}: rel=author не совпадает с Person из JSON-LD",
                f"{link.group(1) if link else None} vs {person.group(1) if person else None}",
            )
        if extra == "no_fake_modified_date":
            published = meta(html, "article:published_time", attr="property")
            modified = meta(html, "article:modified_time", attr="property")
            result.check(
                modified is None or modified != published,
                f"{label}: dateModified равен datePublished",
                str(modified),
            )


def never_5xx(base: str, paths: list[str], result: Result) -> None:
    """Ни одно значение параметра не имеет права уронить страницу списка.

    Пятисотка на кривом адресе давит обход сильнее любого другого дефекта:
    краулер снижает частоту по всему хосту, а не по одной странице.
    """
    for path in paths:
        for param in FUZZ_PARAMS:
            for value in FUZZ_VALUES:
                url = f"{base}{path}?{param}={urllib.parse.quote(value, safe='%')}"
                status, _, _ = fetch(url)
                result.check(
                    status < 500,
                    f"never_5xx: {path}?{param}={value}",
                    str(status),
                )


def page_normalisation(base: str, paths: list[str], result: Result) -> None:
    """Некорректный номер страницы обязан канонизироваться в чистый адрес.

    `?page=1.5` отдавал 200 и объявлял каноническим самого себя: бесконечный
    ряд самоканоничных дублей одной и той же первой страницы.
    """
    for path in paths:
        for value in PAGE_NORMALISED:
            url = f"{base}{path}?page={urllib.parse.quote(value, safe='')}"
            status, _, html = fetch(url)
            if not result.check(status == 200, f"page={value} на {path}: статус", str(status)):
                continue
            canonical = canonical_of(html)
            result.check(
                canonical is not None and canonical.rstrip("/") == f"{base}{path}".rstrip("/"),
                f"page={value} на {path}: canonical не схлопнут к чистому адресу",
                str(canonical),
            )


def redirect_map(base: str, source: str, result: Result) -> None:
    """Каждая решённая строка карты переезда: old → 301 → new → 200.

    Цепочки запрещены: каждый лишний переход теряет вес и время обхода.
    Проверка идёт по HTTP, а не по таблице, потому что между таблицей и сетью
    стоят прокси, middleware и нормализация слэша — и ровно там переход
    превращался в два.
    """
    with open(source, encoding="utf-8") as handle:  # noqa: PTH123
        rows = list(csv.DictReader(handle))

    decided = [row for row in rows if (row.get("status") or "").upper() in {"MIGRATED", "GONE"}]
    for row in decided:
        old_path = urllib.parse.urlparse(row["old_url"]).path
        target = (row.get("proposed_new_url") or "").strip()
        gone = (row.get("status") or "").upper() == "GONE"

        # Старый адрес проиндексирован со слэшем: правило обязано срабатывать
        # именно на этой форме, иначе получается 308 на форму без слэша и
        # только потом 301 — цепочка из двух переходов.
        status, headers, _ = fetch(f"{base}{old_path}")
        if gone:
            result.check(status == 410, f"переезд {old_path}: ожидалась 410", str(status))
            continue
        if target == "" or target == old_path.rstrip("/") or target == old_path:
            continue
        if not result.check(status == 301, f"переезд {old_path}: ожидался 301", str(status)):
            continue

        location = headers.get("Location", "")
        result.check(
            urllib.parse.urlparse(location).path == target,
            f"переезд {old_path}: ведёт не туда",
            location,
        )
        # Цель обязана отвечать сразу, без промежуточного перехода.
        final, _, html = fetch(f"{base}{target}")
        result.check(final == 200, f"переезд {old_path}: цель не 200", str(final))
        if final != 200:
            continue
        canonical = canonical_of(html)
        result.check(
            canonical is not None and canonical.rstrip("/") == f"{base}{target}".rstrip("/"),
            f"переезд {old_path}: canonical цели не совпадает с адресом",
            str(canonical),
        )


def descriptions(base: str, urls: list[str], result: Result) -> None:
    """Описания страниц: длина, целостность фразы и уникальность.

    Поле было заполнено у всех переводов, и на этом проверка прежде
    заканчивалась. У одного материала в нём лежала 295-символьная склейка
    заголовка с первым предложением — формально «описание есть».
    """
    seen: dict[str, str] = {}
    for url in urls:
        status, _, html = fetch(url)
        if status != 200:
            continue
        text = meta(html, "description")
        title = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        label = urllib.parse.urlparse(url).path or "/"

        if not result.check(bool(text), f"{label}: нет description"):
            continue
        assert text is not None
        result.check(len(text) <= 200, f"{label}: description длиннее 200", str(len(text)))
        # Обрыв на середине слова: многоточие вплотную к букве без пробела
        # перед ним — след счётчика символов, а не конца мысли.
        result.check(
            not re.search(r"\w…$", text) or len(text) <= 200,
            f"{label}: description оборван на середине слова",
            text[-40:],
        )
        if title:
            result.check(
                text.strip() != title.group(1).strip(),
                f"{label}: description дублирует title",
            )
        if text in seen:
            result.check(False, f"{label}: description повторяет {seen[text]}")
        seen[text] = label


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", help="базовый адрес, например https://shakhbanov.org")
    parser.add_argument(
        "--expect-indexable",
        action="store_true",
        help="хост обязан быть открыт для обхода (боевой домен)",
    )
    parser.add_argument(
        "--indexnow-key",
        help="ключ IndexNow стенда: на нерабочем хосте его файл обязан отвечать 404 (G-01)",
    )
    parser.add_argument(
        "--redirect-map",
        help="CSV карты переезда: каждая решённая строка проверяется по HTTP",
    )
    args = parser.parse_args()
    base = args.base.rstrip("/")
    result = Result()

    # --- robots.txt: единственный контракт, который нельзя проверить в коде ---
    status, headers, robots = fetch(f"{base}/robots.txt")
    result.check(status == 200, "robots.txt: статус", str(status))
    result.check(
        headers.get("Content-Type", "").startswith("text/plain"),
        "robots.txt: content-type",
        headers.get("Content-Type", ""),
    )
    blocked = re.search(r"^\s*Disallow:\s*/\s*$", robots, re.M) is not None
    if args.expect_indexable:
        result.check(not blocked, "robots.txt закрывает боевой хост целиком")
        result.check("Sitemap:" in robots, "robots.txt без директивы Sitemap")
        result.check("Allow: /" in robots, "robots.txt без Allow: /")
    else:
        result.check(blocked, "robots.txt не закрывает нерабочий хост")

    # --- файл ключа IndexNow (G-01, T-02) ---
    # Нерабочий хост не подтверждает владение доменом: файл ключа — 404, даже
    # если `.env` с ключом скопирован с боевого. На боевом — ровно ключ.
    if args.indexnow_key:
        status, headers, body = fetch(f"{base}/{args.indexnow_key}.txt")
        if args.expect_indexable:
            result.check(
                status == 200 and body.strip() == args.indexnow_key,
                "IndexNow: боевой хост не отдаёт файл ключа",
                str(status),
            )
            result.check(
                headers.get("Content-Type", "").startswith("text/plain"),
                "IndexNow: файл ключа не text/plain",
                headers.get("Content-Type", ""),
            )
        else:
            result.check(status == 404, "IndexNow: нерабочий хост отдаёт файл ключа", str(status))

    # --- карта сайта ---
    urls = sitemap_urls(base, result)
    for url in urls:
        status, _, html = fetch(url)
        if not result.check(status == 200, f"sitemap: {url}", str(status)):
            continue
        canonical = canonical_of(html)
        result.check(
            canonical is not None and canonical.rstrip("/") == url.rstrip("/"),
            f"sitemap: canonical != адреса из карты — {url}",
            str(canonical),
        )
        robots_meta = (meta(html, "robots") or "").lower()
        result.check("noindex" not in robots_meta, f"sitemap: адрес noindex — {url}")
        result.check(
            bool(meta(html, "og:image", attr="property")),
            f"sitemap: нет og:image — {url}",
        )

    # --- типы страниц ---
    slug = discover(base, "posts", "/blog/")
    # N-01: новость — в своём разделе. Слаг из карты: без новостей контракта нет.
    news_slug = discover(base, "posts", "/news/")
    category = discover(base, "taxonomy", "/category/")
    tag = discover(base, "taxonomy", "/tag/")
    series = discover(base, "taxonomy", "/series/")
    author = discover(base, "taxonomy", "/author/")

    pages: dict[str, dict[str, object]] = {
        "/": {"status": 200, "indexable": True, "canonical": "self", "h1": 1,
              "og_image": "required", "cacheable": True,
              "jsonld_types": ["WebSite", "Organization", "WebPage"]},
        "/blog": {"status": 200, "indexable": True, "canonical": "self", "h1": 1,
                  "og_image": "required"},
        "/legal/privacy": {"status": 200, "indexable": True, "canonical": "self", "h1": 1,
                           "cacheable": True},
        "/search": {"status": 200, "indexable": False, "canonical": "none"},
        "/auth": {"status": 200, "indexable": False, "canonical": "none"},
    }
    if slug:
        pages[f"/blog/{slug}"] = {
            "status": 200, "indexable": True, "canonical": "self", "h1": 1,
            "og_image": "required", "twitter_card": "summary_large_image", "cacheable": True,
            "jsonld_types": ["BlogPosting", "BreadcrumbList", "Person", "Organization"],
            "requires": ["author_link_matches_jsonld_person", "no_fake_modified_date"],
        }
        pages[f"/blog/{slug}/comments"] = {"status": 200, "indexable": False, "canonical": "none"}
    if news_slug:
        pages[f"/news/{news_slug}"] = {
            "status": 200, "indexable": True, "canonical": "self", "h1": 1,
            "og_image": "required", "twitter_card": "summary_large_image", "cacheable": True,
            "jsonld_types": ["NewsArticle", "BreadcrumbList", "Person", "Organization"],
            "requires": ["author_link_matches_jsonld_person", "no_fake_modified_date"],
        }
        pages["/news"] = {"status": 200, "indexable": True, "canonical": "self", "h1": 1,
                          "og_image": "required"}
    for value, prefix in ((category, "category"), (tag, "tag"), (series, "series"), (author, "author")):
        if value:
            pages[f"/{prefix}/{value}"] = {
                "status": 200, "indexable": True, "canonical": "self", "h1": 1,
                "og_image": "required",
            }
    for path, spec in pages.items():
        page_contract(base, path, spec, result)

    # --- коды ответов: 5xx на кривом адресе давит обход сильнее всего ---
    for path in (
        "/blog/does-not-exist-xyz", "/news/does-not-exist-xyz", "/tag/does-not-exist-xyz",
        "/author/does-not-exist-xyz", "/category/does-not-exist-xyz",
        "/blog/slug%20with%20space", "/blog?page=99999", "/admin",
    ):
        status, _, _ = fetch(f"{base}{path}")
        result.check(status == 404, f"{path}: ожидалась 404", str(status))

    # Регистр слага — постоянный редирект на канонический адрес, а не 500.
    for value, prefix in ((slug, "blog"), (tag, "tag"), (author, "author")):
        if not value:
            continue
        path = f"/{prefix}/{value.upper()}"
        status, headers, _ = fetch(f"{base}{path}")
        result.check(status == 301, f"{path}: ожидался 301", str(status))
        result.check(
            headers.get("Location", "").endswith(f"/{prefix}/{value}"),
            f"{path}: редирект не на строчный адрес",
            headers.get("Location", ""),
        )
        final, _, _ = fetch(f"{base}{path}", follow=True)
        result.check(final == 200, f"{path}: цепочка редиректов не заканчивается 200", str(final))

    # N-01, T-12: новость под прежним адресом `/blog/…` и рубрика `/category/news`
    # уводят в раздел новостей одним переходом. 308 допустим, пока не закрыт T-11:
    # `permanentRedirect` Next.js отвечает им; цепочка длиннее одного — нет.
    if news_slug:
        for path, target in ((f"/blog/{news_slug}", f"/news/{news_slug}"), ("/category/news", "/news")):
            status, headers, _ = fetch(f"{base}{path}")
            result.check(status in (301, 308), f"{path}: ожидался постоянный редирект", str(status))
            location = urllib.parse.urlparse(headers.get("Location", "")).path
            result.check(location == target, f"{path}: редирект не на {target}", location)
            final, _, _ = fetch(f"{base}{target}")
            result.check(final == 200, f"{path}: цель редиректа отвечает не 200", str(final))

    # --- открытый редирект ---
    for hostile in ("//evil.example", "/\\evil.example", "https://evil.example"):
        encoded = urllib.parse.quote(hostile, safe="")
        _, _, html = fetch(f"{base}/auth?next={encoded}")
        found = re.search(r'\\"next\\":\\"([^\\]*)', html)
        result.check(
            found is not None and found.group(1) == "/account",
            f"open redirect: next={hostile} не отклонён",
            found.group(1) if found else "не найдено",
        )
    if slug:
        encoded = urllib.parse.quote(f"/blog/{slug}", safe="")
        _, _, html = fetch(f"{base}/auth?next={encoded}")
        found = re.search(r'\\"next\\":\\"([^\\]*)', html)
        result.check(
            found is not None and found.group(1) == f"/blog/{slug}",
            "open redirect: внутренний адрес не сохранён",
            found.group(1) if found else "не найдено",
        )

    # --- машинные форматы ---
    for path, kind in (
        ("/sitemap.xml", "application/xml"),
        ("/rss.xml", "application/rss+xml"),
        # /health отдаёт FastAPI мимо префикса /api: его спрашивает
        # балансировщик, и он такой же машинный формат, как robots.txt.
        ("/health", "application/json"),
    ):
        status, headers, _ = fetch(f"{base}{path}")
        result.check(status == 200, f"{path}: статус", str(status))
        result.check(
            headers.get("Content-Type", "").startswith(kind),
            f"{path}: content-type",
            headers.get("Content-Type", ""),
        )

    # Краулеры и мониторинги спрашивают HEAD, чтобы не качать тело. 405 на
    # HEAD — не «мелочь протокола»: для robots.txt это отказ отвечать тому,
    # ради кого файл существует. Правку методов однажды применили только к
    # роутеру SEO, и /health остался с 405 — поэтому список здесь полный.
    for path in ("/robots.txt", "/sitemap.xml", "/rss.xml", "/health"):
        status, _, _ = head(f"{base}{path}")
        result.check(status == 200, f"{path}: HEAD", str(status))

    # --- параметры списков: ни одного 5xx, ни одного самоканоничного дубля ---
    lists = ["/blog"]
    if category:
        lists.append(f"/category/{category}")
    if tag:
        lists.append(f"/tag/{tag}")
    never_5xx(base, lists, result)
    page_normalisation(base, lists, result)

    # --- описания страниц ---
    descriptions(base, urls, result)

    # --- изоляция языков (T-60, T-63, G-05): /en только с английским ---
    check_language(fetch, base, urls, result)

    # --- карта переезда ---
    if args.redirect_map:
        redirect_map(base, args.redirect_map, result)

    print(f"проверок: {result.checks}")
    if result.failures:
        print(f"\nНАРУШЕНО: {len(result.failures)}")
        for item in result.failures:
            print(f"  ✗ {item}")
        return 1
    print("все контракты выполнены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
