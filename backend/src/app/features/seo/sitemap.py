"""Сборка карты сайта: индекс, шарды по разделам и запись каждого адреса со всеми языками."""

import math
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

# Модуль только строит XML и никогда его не разбирает, поэтому класс атак,
# от которого защищает defusedxml (XXE, billion laughs), здесь недостижим.
from xml.etree.ElementTree import Element, SubElement  # nosec B405

from sqlalchemy import Select, func, select
from sqlalchemy.sql.elements import ColumnElement

from app.core.config import settings
from app.features.posts.models import Post, PostTranslation
from app.features.seo.base import SeoServiceBase, xml_document
from app.features.seo.sitemap_entries import (
    LEGAL_SLUGS,
    MIN_LOCALES_FOR_HREFLANG,
    SITEMAP_NS,
    SITEMAP_SECTIONS,
    TAXONOMY_GROUPS,
    XHTML_NS,
    SitemapEntry,
    SitemapSection,
    _TaxonomyGroup,
    entries_per_shard,
    shard_path,
)
from app.features.taxonomy.models import Category
from app.shared.enums import Locale
from app.shared.paths import NEWS_CATEGORY, post_section


def _iso(moment: datetime | None) -> str:
    """Дата в формате W3C для sitemap."""
    return (moment or datetime.now(UTC)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _window(entries: list["SitemapEntry"], offset: int, limit: int | None) -> list["SitemapEntry"]:
    """Окно шарда по списку, уже собранному в памяти."""
    return entries[offset:] if limit is None else entries[offset : offset + limit]


def _last_changed() -> ColumnElement[datetime | None]:
    """Самая поздняя содержательная правка в группе материалов.

    Берётся `content_updated_at`, а не `updated_at`: служебную метку строки
    двигает любая запись, включая денормализацию счётчиков и переиндексацию.
    Карта сайта, у которой `lastmod` меняется без изменения текста, обучает
    поисковик не доверять `lastmod` на всём хосте — Google прямо пишет, что
    игнорирует его там, где он оказался ненадёжен.

    Обёртка нужна типам: `func.max` объявлен возвращающим тот же тип, что и
    столбец, а по пустой группе SQL честно отдаёт NULL.
    """
    return func.max(func.coalesce(Post.content_updated_at, Post.published_at))


class SitemapBuilder(SeoServiceBase):
    """Собирает индекс карты сайта и её шарды."""

    async def _latest_change(self) -> datetime | None:
        """Когда блог менялся в последний раз — lastmod главной и ленты."""
        stmt = select(_last_changed()).where(*self._is_live())
        return await self._session.scalar(stmt)

    async def _grouped(self, group: "_TaxonomyGroup") -> list[SitemapEntry]:
        """Строки карты для сущности: слаг плюс дата правки её свежего материала.

        Соединения внутренние, поэтому пустые разделы и теги в карту не
        попадают: страница без единого материала — тонкий контент, и звать
        на неё краулера незачем.
        """
        stmt = self._by_locale(group, _last_changed()).order_by(
            group.slug_column, PostTranslation.locale
        )
        found: dict[str, SitemapEntry] = {}
        for slug, locale, changed in await self._session.execute(stmt):
            entry = found.get(slug)
            if entry is None:
                found[slug] = SitemapEntry(
                    group.template.format(slug), group.changefreq, group.priority, changed, ()
                )
                entry = found[slug]
            latest = max((m for m in (entry.lastmod, changed) if m is not None), default=None)
            found[slug] = replace(
                entry, lastmod=latest, locales=(*(entry.locales or ()), locale)
            )
        return list(found.values())

    def _by_locale(
        self, group: "_TaxonomyGroup", *columns: ColumnElement[datetime | None]
    ) -> Select[tuple[str, Locale, datetime | None]]:
        """Сущности группы по языковым версиям их материалов.

        Страница раздела на языке существует для краулера, только если в ней
        есть материалы этого языка: английская серия из одних русских статей —
        пустая английская страница. Поэтому группировка идёт по паре «слаг,
        язык версии», и порог тегов считается для каждого языка отдельно.
        """
        stmt = select(group.slug_column, PostTranslation.locale, *columns)
        for target, onclause in group.joins:
            stmt = stmt.join(target, onclause)
        stmt = (
            stmt.join(PostTranslation, PostTranslation.post_id == Post.id)
            .where(*self._is_live())
            .group_by(group.slug_column, PostTranslation.locale)
        )
        if group.skip:
            stmt = stmt.where(group.slug_column.not_in(group.skip))
        if group.min_posts:
            # Порог применяется здесь же, а не после выборки: страница ниже
            # порога отвечает `noindex`, и адрес, зовущий краулера на
            # неиндексируемую страницу, — прямое противоречие внутри карты.
            stmt = stmt.having(func.count(Post.id) >= settings.tag_index_threshold)
        return stmt

    async def _page_entries(self, offset: int = 0, limit: int | None = None) -> list[SitemapEntry]:
        """Постоянные страницы сайта."""
        changed = await self._latest_change()
        entries = [
            SitemapEntry("/", "daily", "1.0", changed),
            SitemapEntry("/blog", "daily", "0.9", changed),
            *await self._news_archive(),
            # Страница о владельце: для поисковика и для LLM это узел, которым
            # автор статей связывается с человеком и его профилями.
            SitemapEntry("/about-me", "yearly", "0.5", None),
            # Витрина проектов: связывает автора с продуктами, которые он
            # довёл до работы, и уводит на их домены. Меняется реже блога, но
            # чаще страницы о владельце — проект добавляется правкой списка.
            SitemapEntry("/projects", "monthly", "0.6", None),
            # Форма связи: единственная страница, на которую читатель приходит
            # с намерением написать, а не прочитать. Для поисковика это ещё и
            # сигнал доступности автора.
            SitemapEntry("/feedback", "yearly", "0.4", None),
            *(
                SitemapEntry(f"/legal/{slug}", "yearly", "0.2", None, (Locale.RU,))
                for slug in LEGAL_SLUGS
            ),
        ]
        return _window(entries, offset, limit)

    async def _news_archive(self) -> list[SitemapEntry]:
        """Архив `/news` (D-09) — на тех языках, где новости есть.

        Пустой архив в карту не идёт: страница без единой новости — тонкий
        контент, и сам архив без новостей отвечает 404.
        """
        stmt = (
            select(PostTranslation.locale, _last_changed())
            .join(Post, Post.id == PostTranslation.post_id)
            .join(Category, Category.id == Post.category_id)
            .where(*self._is_live(), Category.slug == NEWS_CATEGORY)
            .group_by(PostTranslation.locale)
            .order_by(PostTranslation.locale)
        )
        rows = (await self._session.execute(stmt)).all()
        if not rows:
            return []
        latest = max((changed for _, changed in rows if changed is not None), default=None)
        return [SitemapEntry("/news", "hourly", "0.8", latest, tuple(row[0] for row in rows))]

    def _post_window(
        self, offset: int, limit: int | None
    ) -> Select[tuple[UUID, str, datetime | None, datetime | None, str]]:
        """Материалы одного шарда в фиксированном порядке — без переводов.

        Рубрика приходит внешним соединением: у материала без раздела она NULL,
        хотя аннотация столбца этого не знает.
        """
        stmt = (
            select(
                Post.id,
                Post.slug,
                Post.content_updated_at,
                Post.published_at,
                Category.slug.label("category_slug"),
            )
            .outerjoin(Category, Category.id == Post.category_id)
            .where(*self._is_live())
            # Порядок обязан быть полным, а не «по дате»: шард берётся через
            # OFFSET/LIMIT, и при совпадающих датах публикации СУБД вправе
            # вернуть строки в другом порядке на соседних запросах. Материал
            # тогда попал бы в два шарда сразу или не попал ни в один.
            .order_by(Post.published_at.desc(), Post.id.desc())
            .offset(offset)
        )
        return stmt if limit is None else stmt.limit(limit)

    async def _post_entries(self, offset: int = 0, limit: int | None = None) -> list[SitemapEntry]:
        """Материалы блога с их настоящими языковыми версиями.

        Окно шарда режется в SQL, а не в памяти, и выбираются только те
        столбцы, которые доезжают до XML. Полная выборка `Post` тянула бы за
        собой `body_md` и `body_html` каждого перевода: на шарде в пятьдесят
        тысяч материалов это сотни мегабайт ради адреса и даты.
        """
        # Окно уже несёт все нужные столбцы, поэтому обратного соединения с
        # `posts` нет: оставаясь в запросе, оно давало планировщику повод
        # соединять пятьдесят тысяч строк с пятьюдесятью тысячами вложенным
        # циклом. Остаётся один outer join к переводам по индексу post_id.
        window = self._post_window(offset, limit).subquery()
        stmt = (
            select(
                window.c.id,
                window.c.slug,
                window.c.content_updated_at,
                window.c.published_at,
                window.c.category_slug,
                PostTranslation.locale,
                PostTranslation.slug,
            )
            .outerjoin(PostTranslation, PostTranslation.post_id == window.c.id)
            .order_by(window.c.published_at.desc(), window.c.id.desc())
        )
        found: dict[UUID, SitemapEntry] = {}
        rows = await self._session.execute(stmt)
        for post_id, slug, updated, published, category, locale, address in rows:
            # Раздел адреса — из рубрики: новость живёт в `/news` (D-09).
            section = post_section(category)
            entry = found.get(post_id)
            if entry is None:
                found[post_id] = SitemapEntry(
                    f"/{section}/{slug}", "monthly", "0.8", updated or published, ()
                )
                entry = found[post_id]
            if locale is not None:
                found[post_id] = replace(
                    entry,
                    locales=(*(entry.locales or ()), locale),
                    locale_paths=(*entry.locale_paths, (locale, f"/{section}/{address}")),
                )
        # Материал без единого перевода в карту не идёт: версии нет ни на одном
        # языке, и его адрес отвечает 404.
        return [entry for entry in found.values() if entry.locales]

    async def _taxonomy_entries(
        self, offset: int = 0, limit: int | None = None
    ) -> list[SitemapEntry]:
        """Разделы, серии, теги и авторы — узлы перелинковки блога.

        Окно режется после сборки: разделов, серий и авторов конечное число, а
        четыре выборки уже сгруппированы. Порядок групп и сортировка внутри
        группы фиксированы, поэтому граница шарда не плавает между запросами.
        """
        entries: list[SitemapEntry] = []
        for group in TAXONOMY_GROUPS:
            entries.extend(await self._grouped(group))
        return _window(entries, offset, limit)

    async def _section_length(self, section: SitemapSection) -> int:
        """Сколько строк выборки в разделе — знаменатель числа шардов."""
        if section == "pages":
            return len(await self._page_entries())
        if section == "posts":
            stmt = select(func.count()).select_from(Post).where(*self._is_live())
            return await self._session.scalar(stmt) or 0
        total = 0
        for group in TAXONOMY_GROUPS:
            inner = self._by_locale(group).subquery()
            counted = select(func.count(func.distinct(inner.c[0])))
            total += await self._session.scalar(counted) or 0
        return total

    async def shards(self) -> list[tuple[SitemapSection, int]]:
        """Все шарды всех разделов в том порядке, в каком их перечисляет индекс."""
        per_shard = entries_per_shard()
        found: list[tuple[SitemapSection, int]] = []
        for section in SITEMAP_SECTIONS:
            count = max(1, math.ceil(await self._section_length(section) / per_shard))
            found.extend((section, index) for index in range(1, count + 1))
        return found

    async def sitemap_index(self) -> bytes:
        """Индекс карт сайта: по файлу на тип страниц, с разбиением по лимиту."""
        root = Element("sitemapindex", {"xmlns": SITEMAP_NS})
        changed = _iso(await self._latest_change())
        for section, index in await self.shards():
            node = SubElement(root, "sitemap")
            SubElement(node, "loc").text = f"{settings.site_url}{shard_path(section, index)}"
            SubElement(node, "lastmod").text = changed
        return xml_document(root)

    async def sitemap(self, section: SitemapSection, index: int = 1) -> bytes | None:
        """XML-карта одного шарда раздела с приоритетами, частотами и hreflang.

        `None` — шарда с таким номером не существует: маршрут обязан ответить
        на него 404, а не пустым `urlset`. Пустая карта по адресу, которого нет
        в индексе, — это мягкая 404 в форме валидного XML.
        """
        builders = {
            "pages": self._page_entries,
            "posts": self._post_entries,
            "taxonomy": self._taxonomy_entries,
        }
        per_shard = entries_per_shard()
        entries = await builders[section]((index - 1) * per_shard, per_shard)
        if not entries and index > 1:
            return None
        urlset = Element("urlset", {"xmlns": SITEMAP_NS, "xmlns:xhtml": XHTML_NS})
        for entry in entries:
            self._append_url(urlset, entry)
        return xml_document(urlset)

    async def indexable_urls(self) -> dict[str, datetime | None]:
        """Все адреса карты сайта с их `lastmod` — ровно те, что попадают в XML.

        Это и есть список индексируемых страниц для IndexNow: в карте только
        опубликованное, канонические адреса каждой языковой версии и
        указатели выше порога. Второго списка правил нет — разойтись не с чем.
        """
        found: dict[str, datetime | None] = {}
        for build in (self._page_entries, self._post_entries, self._taxonomy_entries):
            for entry in await build():
                for locale in entry.in_locales():
                    found[self._loc(entry, locale)] = entry.lastmod
        return found

    def _loc(self, entry: SitemapEntry, locale: Locale) -> str:
        """Канонический адрес строки карты на языке."""
        return self._url(entry.path_for(locale), locale)

    def _append_url(self, urlset: Element, entry: SitemapEntry) -> None:
        """Добавляет адрес вместе с его языковыми альтернативами.

        hreflang появляется только когда языковых версий действительно
        несколько. Одна включённая локаль — это не «сайт без перевода», а сайт
        на одном языке: объявлять альтернативы там не о чем.
        """
        locales = entry.in_locales()
        for locale in locales:
            url = SubElement(urlset, "url")
            SubElement(url, "loc").text = self._loc(entry, locale)
            if entry.lastmod is not None:
                SubElement(url, "lastmod").text = _iso(entry.lastmod)
            SubElement(url, "changefreq").text = entry.changefreq
            SubElement(url, "priority").text = entry.priority
            if len(locales) < MIN_LOCALES_FOR_HREFLANG:
                continue
            for alternate in (*locales, None):
                SubElement(
                    url,
                    f"{{{XHTML_NS}}}link",
                    {
                        "rel": "alternate",
                        "hreflang": alternate.value if alternate else "x-default",
                        "href": self._loc(entry, alternate or Locale.RU),
                    },
                )
