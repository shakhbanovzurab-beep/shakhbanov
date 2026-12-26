"""Карта сайта как данные: разделы и шарды, запись адреса с языками, группы рубрик и тегов."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

# Модуль только строит XML и никогда его не разбирает, поэтому класс атак,
# от которого защищает defusedxml (XXE, billion laughs), здесь недостижим.
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.sql.elements import ColumnElement

from app.core.config import settings
from app.features.posts.models import Post
from app.features.taxonomy.models import Category, Series, Tag, post_tags
from app.features.users.models import User
from app.shared.enums import Locale
from app.shared.paths import NEWS_CATEGORY

SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"


XHTML_NS = "http://www.w3.org/1999/xhtml"
MAX_URLS_PER_SITEMAP = 50_000
# Ниже двух языковых версий объявлять альтернативы нечем: одиночная
# самоссылка hreflang ничего не сообщает поисковику.
MIN_LOCALES_FOR_HREFLANG = 2

# Карта сайта разбита по типам страниц, а не свалена в один файл. Так видно,
# какой раздел обновился, а лимит в пятьдесят тысяч адресов перестаёт быть
# потолком блога: упереться в него может только один из разделов.
SitemapSection = Literal["pages", "posts", "taxonomy"]


SITEMAP_SECTIONS: tuple[SitemapSection, ...] = ("pages", "posts", "taxonomy")


# Раздел карты, переросший лимит протокола, разбивается на шарды. Первый шард
# сохраняет исторический адрес `/sitemap-posts.xml` — он уже разослан
# поисковикам и лежит в индексе; второй и далее получают суффикс с номером.
_SHARD_PATTERN = re.compile(r"(?P<section>[a-z]+)(?:-(?P<index>[1-9][0-9]{0,4}))?")


def parse_shard(raw: str) -> tuple[SitemapSection, int] | None:
    """Разбирает `posts` и `posts-2` в пару «раздел, номер шарда».

    Возвращает `None` на всём, что не является известным разделом: маршрут
    карты объявлен шаблоном, и без разбора он отвечал бы двумястами на любой
    адрес вида `/sitemap-<что угодно>.xml`.
    """
    match = _SHARD_PATTERN.fullmatch(raw)
    if match is None:
        return None
    name = match.group("section")
    index = int(match.group("index") or 1)
    # Перебор вместо приведения типа: так `Literal` сужается самим mypy, а не
    # обещанием разработчика.
    for section in SITEMAP_SECTIONS:
        if section == name:
            return section, index
    return None


def shard_path(section: SitemapSection, index: int) -> str:
    """Адрес шарда. Первый — без номера, ради совместимости со старым индексом."""
    suffix = "" if index <= 1 else f"-{index}"
    return f"/sitemap-{section}{suffix}.xml"


def entries_per_shard() -> int:
    """Сколько строк выборки помещается в один шард.

    Лимит протокола — пятьдесят тысяч `<url>`, а не пятьдесят тысяч
    материалов: строка выборки разворачивается в отдельный адрес на каждую
    включённую локаль. Поэтому потолок делится на число локалей. Без этого
    деления пятьдесят тысяч материалов при двух языках дали бы сто тысяч
    адресов в одном файле — и формально пройденную проверку «строк не больше
    пятидесяти тысяч».
    """
    return max(1, MAX_URLS_PER_SITEMAP // len(_enabled()))


# Юридические документы: меняются раз в год и веса почти не имеют, но без них
# политика и оферта остаются страницами, на которые ведёт только форма
# регистрации.
LEGAL_SLUGS = (
    "privacy",
    "consent",
    "newsletter",
    "publication",
    "cookies",
    "recommendations",
    "offer",
)


def _enabled() -> tuple[Locale, ...]:
    """Языки, которые сайт реально отдаёт. Порядок задаёт настройка."""
    return tuple(settings.enabled_locales) or (Locale.RU,)


@dataclass(frozen=True, slots=True)
class SitemapEntry:
    """Строка карты сайта вместе с языковыми версиями адреса."""

    path: str
    changefreq: str
    priority: str
    lastmod: datetime | None = None
    locales: tuple[Locale, ...] | None = None
    # Адрес на конкретном языке там, где он не сводится к префиксу. У страниц
    # указателей путь общий, у материала — свой на каждом языке: слаг
    # принадлежит языковой версии.
    locale_paths: tuple[tuple[Locale, str], ...] = ()

    def in_locales(self) -> tuple[Locale, ...]:
        """Языковые версии строки, суженные до включённых на сайте."""
        enabled = _enabled()
        if self.locales is None:
            return enabled
        # Пустой кортеж, а не откат на первый язык сайта: у материала,
        # написанного только на выключенном языке, адреса на включённых нет.
        return tuple(item for item in self.locales if item in enabled)

    def path_for(self, locale: Locale) -> str:
        """Путь строки на нужном языке — без префикса языка."""
        for item, path in self.locale_paths:
            if item == locale:
                return path
        return self.path


@dataclass(frozen=True, slots=True)
class _TaxonomyGroup:
    """Как собрать строки карты для одного вида страниц-указателей."""

    template: str
    changefreq: str
    priority: str
    slug_column: InstrumentedAttribute[str]
    joins: tuple[tuple[Any, ColumnElement[bool]], ...]
    # Порог числа материалов, ниже которого страница-указатель в карту не
    # попадает. `None` — порога нет.
    min_posts: bool = False
    # Слаги, чья страница-указатель живёт под другим адресом и в карту под
    # этим не идёт: рубрика новостей — это архив `/news` (D-09).
    skip: tuple[str, ...] = ()


# Приоритеты убывают по широте темы: серия — готовый курс, раздел — рубрика,
# тег — срез, страница автора — оглавление всего написанного.
TAXONOMY_GROUPS: tuple[_TaxonomyGroup, ...] = (
    _TaxonomyGroup(
        "/series/{}",
        "weekly",
        "0.7",
        Series.slug,
        ((Post, Post.series_id == Series.id),),
    ),
    _TaxonomyGroup(
        "/category/{}",
        "weekly",
        "0.6",
        Category.slug,
        ((Post, Post.category_id == Category.id),),
        skip=(NEWS_CATEGORY,),
    ),
    _TaxonomyGroup(
        "/tag/{}",
        "weekly",
        "0.5",
        Tag.slug,
        (
            (post_tags, post_tags.c.tag_id == Tag.id),
            (Post, Post.id == post_tags.c.post_id),
        ),
        # Единственная группа с порогом: тегов заводят десятками, и каждый
        # одноразовый — тонкая страница, дублирующая материал. Разделы, серии
        # и авторы заводятся осознанно, и порог им не нужен.
        min_posts=True,
    ),
    _TaxonomyGroup(
        "/author/{}",
        "weekly",
        "0.4",
        User.slug,
        ((Post, Post.author_id == User.id),),
    ),
)
