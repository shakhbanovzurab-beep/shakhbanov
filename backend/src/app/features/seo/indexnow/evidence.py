"""Чем база объясняет уход адреса из карты сайта и какой ответ сайта это подтвердит.

Выход из карты — повод проверить, а не доказательство удаления: карта могла
не собраться, язык — выключиться настройкой, а материал — остаться
опубликованным. Поэтому для статьи сначала спрашивается база: что с
материалом по этому адресу сейчас. Если база говорит «опубликован и
индексируем», сообщать об удалении нельзя — это противоречие, и оно
поднимается человеку. Если база объясняет уход, ожидаемый ответ сайта
выводится из объяснения и потом сверяется с настоящим ответом.
"""

import re
from dataclasses import dataclass
from http import HTTPStatus
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.features.posts.models import Post, PostSlugHistory, PostTranslation
from app.features.seo.indexnow.guard import path_of
from app.features.seo.models import Redirect
from app.shared.enums import Locale, PostStatus

GONE: Final = frozenset({404, 410})
# 308 принимается, пока не закрыт T-11: смена слага сейчас отвечает 308-м
# через `permanentRedirect` Next.js. Код редиректа сторожит гейт G-06, а не
# Гонец — его дело сообщить, что адрес больше не живёт сам по себе.
MOVED: Final = frozenset({301, 308})
# Материал живёт в `/blog` или, если это новость, в `/news` (D-09).
_ARTICLE: Final = re.compile(r"/(?:blog|news)/(?P<slug>[^/]+)")


@dataclass(frozen=True, slots=True)
class Expectation:
    """Какой ответ сайта подтверждает, что адреса больше нет."""

    statuses: frozenset[int]
    # Страница осталась, но закрыта от индекса: 200 с `noindex` — тоже уход.
    noindex_ok: bool
    reason: str
    # База утверждает, что адрес должен жить: сообщать об удалении нельзя.
    contradiction: str | None = None


def _locale_and_path(path: str) -> tuple[Locale, str]:
    """Язык по префиксу и путь без него."""
    if path == "/en" or path.startswith("/en/"):
        return Locale.EN, path[len("/en") :] or "/"
    return Locale.RU, path


async def _rule(session: AsyncSession, path: str) -> Redirect | None:
    """Правило карты переезда для пути, если оно есть."""
    rule: Redirect | None = await session.scalar(
        select(Redirect).where(Redirect.old_path == path),
    )
    return rule


async def _article(session: AsyncSession, locale: Locale, slug: str) -> Expectation:
    """Что база знает о статье по адресу языковой версии."""
    translation = await session.scalar(
        select(PostTranslation)
        .where(PostTranslation.locale == locale, PostTranslation.slug == slug)
        .options(selectinload(PostTranslation.post)),
    )
    if translation is not None:
        post = translation.post
        if post.status == PostStatus.PUBLISHED and post.is_indexable:
            return Expectation(
                frozenset(),
                noindex_ok=False,
                reason="материал опубликован",
                contradiction="материал опубликован и индексируем, а адреса нет в карте сайта",
            )
        if post.status == PostStatus.PUBLISHED:
            return Expectation(frozenset(), noindex_ok=True, reason="материал закрыт от индекса")
        return Expectation(GONE, noindex_ok=False, reason=f"материал в статусе {post.status}")

    renamed = await session.scalar(
        select(Post)
        .join(PostSlugHistory, PostSlugHistory.post_id == Post.id)
        .where(PostSlugHistory.slug == slug),
    )
    if renamed is not None:
        if renamed.status == PostStatus.PUBLISHED:
            return Expectation(MOVED, noindex_ok=False, reason="слаг материала сменился")
        return Expectation(GONE, noindex_ok=False, reason="прежний слаг снятого материала")
    return Expectation(GONE, noindex_ok=False, reason="материала с таким адресом нет")


async def expectation(session: AsyncSession, url: str) -> Expectation:
    """Ожидаемый ответ сайта на адрес, который больше не должен жить."""
    path = path_of(url)
    rule = await _rule(session, path)
    if rule is not None:
        statuses = GONE if rule.status == HTTPStatus.GONE or rule.new_path is None else MOVED
        return Expectation(statuses, noindex_ok=False, reason="правило карты переезда")
    locale, bare = _locale_and_path(path)
    found = _ARTICLE.fullmatch(bare)
    if found is not None:
        return await _article(session, locale, found.group("slug"))
    # Указатели и постоянные страницы: базы, которая бы их объясняла, нет —
    # их состав вычисляет сама карта. Остаётся ответ сайта: он обязан сказать
    # «нет», «переехало» или «не индексировать».
    return Expectation(GONE | MOVED, noindex_ok=True, reason="страница вышла из карты сайта")
