"""Фиды RSS: последние материалы языковой версии, при желании одной рубрики."""

from datetime import UTC, datetime

# Модуль только строит XML и никогда его не разбирает, поэтому класс атак,
# от которого защищает defusedxml (XXE, billion laughs), здесь недостижим.
from xml.etree.ElementTree import Element, SubElement  # nosec B405

from sqlalchemy import or_

from app.core.config import settings
from app.features.posts.models import Post
from app.features.posts.queries import PostQueries
from app.features.seo.base import SeoServiceBase, xml_document
from app.features.taxonomy.models import Category
from app.shared.content import excerpt
from app.shared.enums import Locale
from app.shared.paths import NEWS_CATEGORY, post_section

ATOM_NS = "http://www.w3.org/2005/Atom"
RSS_LIMIT = 50


def _rfc822(moment: datetime | None) -> str:
    """Дата в формате RFC 822 для RSS."""
    return (moment or datetime.now(UTC)).astimezone(UTC).strftime("%a, %d %b %Y %H:%M:%S +0000")


class Feeds(SeoServiceBase):
    """Собирает RSS для читателей и агрегаторов."""

    async def _feed_posts(self, locale: Locale, category: str | None) -> list[Post]:
        """Материалы фида: последние версии этого языка по блогу или по разделу.

        Фид блога новостей не несёт (D-09): у них свой раздел и свой фид —
        `?category=news`. Иначе лента статей тонула бы в заметках машины.
        """
        stmt = self._published().where(PostQueries.in_locale(locale)).limit(RSS_LIMIT)
        if category is not None:
            stmt = stmt.join(Category, Category.id == Post.category_id).where(
                Category.slug == category,
            )
        else:
            stmt = stmt.outerjoin(Category, Category.id == Post.category_id).where(
                or_(Category.slug.is_(None), Category.slug != NEWS_CATEGORY),
            )
        return list((await self._session.scalars(stmt)).unique().all())

    async def rss(self, locale: Locale = Locale.RU, category: str | None = None) -> bytes:
        """RSS-фид блога целиком или одного его раздела.

        Раздельные фиды — не украшение: читателю временных рядов не нужны
        уведомления обо всём подряд, а агрегаторы разносят такие фиды по
        разным лентам.
        """
        rss = Element("rss", {"version": "2.0", "xmlns:atom": ATOM_NS})
        channel = SubElement(rss, "channel")
        path = "/rss.xml" if category is None else f"/rss.xml?category={category}"

        SubElement(channel, "title").text = settings.project_name
        SubElement(channel, "link").text = self._url("/", locale)
        SubElement(channel, "description").text = (
            "Разборы статей, код и проверка гипотез на своих данных"
            if locale == Locale.RU
            else "Papers taken apart, code written, hypotheses tested on my own data"
        )
        SubElement(channel, "language").text = locale.value
        SubElement(channel, "lastBuildDate").text = _rfc822(None)
        # Валидаторы фидов требуют, чтобы канал знал собственный адрес:
        # без self-ссылки агрегатор не умеет обновлять подписку при переезде.
        SubElement(
            channel,
            f"{{{ATOM_NS}}}link",
            {"rel": "self", "type": "application/rss+xml", "href": self._url(path, locale)},
        )

        for post in await self._feed_posts(locale, category):
            # Только версия языка фида: английский фид с русским заголовком и
            # адресом `/en/blog/<русский слаг>` — та же подмена языка, что и
            # на странице, только в агрегаторе.
            translation = post.translation(locale)
            if translation is None:
                continue
            item = SubElement(channel, "item")
            category_slug = post.category.slug if post.category is not None else None
            link = self._url(f"/{post_section(category_slug)}/{translation.slug}", locale)
            SubElement(item, "title").text = translation.title
            SubElement(item, "link").text = link
            SubElement(item, "guid", {"isPermaLink": "true"}).text = link
            SubElement(item, "pubDate").text = _rfc822(post.published_at)
            SubElement(item, "description").text = excerpt(translation.lead, 400)
            if post.category is not None:
                SubElement(item, "category").text = (
                    post.category.name_en if locale == Locale.EN else post.category.name_ru
                )

        return xml_document(rss)
