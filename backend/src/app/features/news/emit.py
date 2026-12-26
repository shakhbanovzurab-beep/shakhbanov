"""Сборка черновика в файл — имя и содержимое.

Статья — файл в каталоге, а не строка в базе: так устроена публикация в этом
проекте, и машина обязана ей соответствовать. Выигрыш прямой — проверка
заголовка уже написана, правки видны в diff, а неудачную публикацию можно
откатить как обычный коммит.

**Файл здесь собирается, но не записывается,** и это не стилистика, а
устройство развёртывания. Письмо идёт в воркере, у которого нет ни
репозитория, ни каталога `content/`, ни git: его образ собран из одного
`backend/`, `/app` намеренно неизменяем, а процесс работает от
непривилегированного пользователя. Записывает файл выпуск — на хосте, в
одноразовом контейнере с примонтированным репозиторием, тем же способом, что
и публикация статьи человеком.

Между письмом и выпуском готовый текст живёт в базе и читателю не виден. Это
и отделяет его от публикации: пока человек не сказал «выпускай», файла нет
нигде.

Заголовок файла собирается кодом, а не моделью. Контракт полей задан
публикацией, длины проверяются здесь же: доверять модели соблюдение формата,
который проверяет отдельный гейт, значит узнавать о нарушении последним.
"""

import re
from dataclasses import dataclass
from datetime import date
from typing import Final

from app.features.news.writing import Article, Meta
from app.shared.enums import Locale

#: Раздел, в котором живут новости. Название пишется как обычное слово: капс
#: уехал бы в разметку Schema.org и в хлебные крошки, где кричать незачем.
CATEGORY: Final = "Новости"
CATEGORY_EN: Final = "News"
CATEGORY_SLUG: Final = "news"

#: Пределы длин из контракта заголовка. Проверяются кодом после ответа модели,
#: а не доверяются ей: гейт материалов всё равно проверит, и узнавать о
#: нарушении от него — узнавать последним.
SEO_TITLE_MAX: Final = 60
SEO_DESCRIPTION_MAX: Final = 160

#: Сколько разделов обязано быть в теле: из них собирается оглавление.
MIN_SECTIONS: Final = 2

_SLUG_RE: Final = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_H1_RE: Final = re.compile(r"^#\s", re.MULTILINE)
_H2_RE: Final = re.compile(r"^##\s", re.MULTILINE)
_OWN_SOURCES_RE: Final = re.compile(r"^##\s+(источники|sources)\s*$", re.MULTILINE | re.IGNORECASE)
_CYRILLIC_RE: Final = re.compile(r"[а-яё]", re.IGNORECASE)


class EmitError(Exception):
    """Черновик не соответствует контракту заголовка.

    Отдельный вид ошибки: это не сбой сети и не отказ модели, а несоблюдение
    формата, который проверяет публикация. Такой черновик не доходит до
    выпуска: он остаётся в базе со следом о причине, чтобы человек смотрел на
    готовое, а не на полуфабрикат.
    """


@dataclass(frozen=True, slots=True)
class Emitted:
    """Собранный файл: как его назвать и что в нём."""

    name: str
    slug: str
    locale: Locale
    text: str


def _clip(text: str, limit: int) -> str:
    """Обрезает по границе слова, если модель не уложилась в предел."""
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    return clean[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:—-")


def _quote(value: str) -> str:
    """Значение для YAML в двойных кавычках."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def check_slug(slug: str, locale: Locale, russian: str | None = None) -> str:
    """Проверяет адрес языковой версии.

    Английский слаг не может быть транслитерацией русского. Набор латинских
    букв, полученный из кириллицы, не значит в англоязычной выдаче ничего —
    ни ключевого слова, ни темы, ни человеку, ни краулеру. Совпадение
    допустимо лишь там, где транслитерировать нечего: имя продукта латиницей
    в обоих заголовках.
    """
    clean = slug.strip().lower()
    if not _SLUG_RE.match(clean):
        raise EmitError(f"адрес {slug!r} не из строчной латиницы, цифр и дефисов")
    if locale is Locale.EN and russian is not None and clean == russian and _translit(russian):
        raise EmitError("английский адрес совпал с транслитерацией русского")
    return clean


def _translit(slug: str) -> bool:
    """Похож ли адрес на транслитерацию.

    Признак грубый и намеренно такой: сочетания, которых в английских словах
    почти не бывает, а в транслитерации кириллицы бывают всегда.
    """
    marks = ("iya", "yy", "ye", "yu", "zh", "shch", "kh", "ts", "ova", "nie")
    return sum(mark in slug for mark in marks) >= 1


def check_body(body: str) -> str:
    """Проверяет тело статьи.

    Заголовка первого уровня быть не должно — его даёт `title`, — а разделов
    нужно не меньше двух: из них собирается оглавление.
    """
    text = body.strip()
    if _H1_RE.search(text):
        raise EmitError("в теле есть заголовок первого уровня")
    if len(_H2_RE.findall(text)) < MIN_SECTIONS:
        raise EmitError("в теле меньше двух разделов")
    if _OWN_SOURCES_RE.search(text):
        # Раздел источников собирает код; второй, написанный моделью, был бы
        # без ссылок, и проверка E-13 нашла бы его первым.
        raise EmitError("модель написала свой раздел источников")
    return text


def front_matter(
    article: Article,
    meta: Meta,
    locale: Locale,
    *,
    updated: date,
    russian_slug: str | None = None,
) -> str:
    """Собирает заголовок файла по контракту публикации."""
    slug = check_slug(meta.slug, locale, russian_slug)
    lines = [
        "---",
        f"title: {_quote(article.title.strip())}",
        f"slug: {slug}",
    ]
    if locale is Locale.EN:
        if russian_slug is None:
            raise EmitError("английская версия без привязки к русской")
        lines += [f"post: {russian_slug}", "locale: en"]
    else:
        lines += [
            f"category: {CATEGORY}",
            f"category_en: {CATEGORY_EN}",
            f"category_slug: {CATEGORY_SLUG}",
        ]

    keywords = ", ".join(item.strip() for item in meta.keywords if item.strip())
    lines += [
        f"lead: {_quote(article.lead.strip())}",
        f"seo_title: {_quote(_clip(meta.seo_title, SEO_TITLE_MAX))}",
        f"seo_description: {_quote(_clip(meta.seo_description, SEO_DESCRIPTION_MAX))}",
        f"seo_keywords: {_quote(keywords)}",
        f"og_title: {_quote(_clip(article.title, SEO_TITLE_MAX))}",
        f"og_description: {_quote(_clip(article.lead, SEO_DESCRIPTION_MAX))}",
        f"updated: {updated.isoformat()}",
        "---",
    ]
    return "\n".join(lines)


# Заголовок раздела источников — тот же, что ищет гейт публикации (E-13).
SOURCES_TITLE: Final = {Locale.RU: "Источники", Locale.EN: "Sources"}


#: Как называется дата обращения в строке источника (E-13: «с датой обращения»).
ACCESSED: Final = {Locale.RU: "дата обращения", Locale.EN: "accessed"}


def sources_section(sources: list[tuple[str, str]], locale: Locale, accessed: date) -> str:
    """Раздел «Источники»: страницы, из которых взяты факты новости (E-13, N-03).

    Список собирает код из пакета фактов, а не модель: адрес источника
    модели не показывают вовсе, и сочинить ссылку ей не из чего. Дата
    обращения — дата сборки файла: пакет читается перед письмом того же
    прогона.
    """
    if not sources:
        raise EmitError("у новости нет ни одного источника")
    stamp = f"{ACCESSED[locale]} {accessed.isoformat()}"
    lines = [f"- [{title.replace(']', ')')}]({url}), {stamp}" for title, url in sources]
    return f"## {SOURCES_TITLE[locale]}\n\n" + "\n".join(lines)


#: Раздел кратких фактов (AI-3). Модель его пропускала, хотя промт требует: на
#: первой выпущенной новости 13 октября его не было, а код этого не видел.
SUMMARY_TITLE: Final = {Locale.RU: "Коротко", Locale.EN: "Key points"}

#: Наша кухня, попавшая к читателю. Первая выпущенная новость сообщала в
#: разделе «Чего пока не известно», что «пакет фактов не содержит
#: информации», — читателю это ничего не говорит, а изданию вредит.
_BACKSTAGE: Final = re.compile(
    r"пакет\w*\s+фактов|по\s+имеющимся\s+данным|не\s+содержит\s+информации"
    r"|facts?\s+package|evidence\s+(?:package|item)|the\s+package\s+(?:does\s+not|doesn't)",
    re.IGNORECASE,
)


def check_form(body: str, locale: Locale) -> None:
    """Требования к форме, которые модель нарушала, а проверить можно кодом."""
    title = SUMMARY_TITLE[locale]
    if not re.search(rf"^##\s+{re.escape(title)}\s*$", body, re.MULTILINE):
        raise EmitError(f"нет раздела «{title}» (AI-3)")
    leak = _BACKSTAGE.search(body)
    if leak:
        raise EmitError(f"служебная формулировка в тексте: «{leak.group(0)}»")


def render(
    article: Article,
    meta: Meta,
    locale: Locale,
    *,
    updated: date,
    sources: list[tuple[str, str]],
    russian_slug: str | None = None,
) -> str:
    """Готовый файл: заголовок, тело и источники."""
    head = front_matter(article, meta, locale, updated=updated, russian_slug=russian_slug)
    body = check_body(article.body_md)
    check_form(body, locale)
    return f"{head}\n\n{body}\n\n{sources_section(sources, locale, updated)}\n"


def compose(
    article: Article,
    meta: Meta,
    locale: Locale,
    *,
    updated: date,
    sources: list[tuple[str, str]],
    russian_slug: str | None = None,
) -> Emitted:
    """Собирает файл черновика: имя и содержимое.

    **Обе версии лежат под общим именем**, и это правило публикации, а не
    соглашение модуля: материал собирается из файлов `имя.md` и `имя.en.md`,
    лежащих рядом. Адрес английской версии при этом свой и живёт в поле
    `slug` внутри файла — так и устроены настоящие материалы блога, где
    `lebon-psihologiya-narodov-i-mass.en.md` открывается по адресу
    `le-bon-psychology-of-crowds`.

    Первая редакция называла английский файл по английскому слагу, и
    публикация видела два отдельных материала вместо двух версий одного.
    Английская версия сама по себе материалом не становится — она получила бы
    отказ, а русская вышла бы одна.
    """
    text = render(
        article, meta, locale, updated=updated, sources=sources, russian_slug=russian_slug
    )
    slug = check_slug(meta.slug, locale, russian_slug)
    base = russian_slug if locale is Locale.EN else slug
    name = f"{base}.en.md" if locale is Locale.EN else f"{base}.md"
    return Emitted(name=name, slug=slug, locale=locale, text=text)


def looks_russian(text: str) -> bool:
    """Есть ли в тексте кириллица.

    Нужна одна проверка, которую нельзя поручить модели: английская версия,
    написанная по-русски, — не редкость, когда обе пишутся из одного пакета.
    """
    return bool(_CYRILLIC_RE.search(text))
