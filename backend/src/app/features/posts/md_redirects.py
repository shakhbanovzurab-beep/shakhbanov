"""Переезды адреса при публикации: поиск материала по прежним слагам и карта редиректов."""

from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Реестр моделей: без него SQLAlchemy не связывает отношения между слайсами.
from app import models as _models  # noqa: F401
from app.core.logging import get_logger
from app.features.posts.md_files import Material, category_of, public_path
from app.features.posts.models import Post, PostSlugHistory
from app.features.posts.repository import PostRepository
from app.features.seo.models import Redirect
from app.features.seo.redirects import normalize_path

log = get_logger(__name__)


_REDIRECT_STATUS: Final = 301


def _former_slugs(material: Material) -> list[str]:
    """Прежние адреса самого блога из `redirect_from` — без чужих путей.

    Из всей карты переезда опознавать материал вправе только адрес вида
    `/blog/…` или `/news/…`: это его собственное прежнее место. Адрес старого сайта
    (`/gyustav-lebon-…/`) ничего о материале не говорит — по нему когда-то
    жила страница другой платформы.
    """
    slugs = []
    for article in material.articles:
        for raw in article.redirects:
            path = normalize_path(raw)
            head, _, slug = path.rpartition("/")
            if head in {"/blog", "/en/blog", "/news", "/en/news"} and slug:
                slugs.append(slug)
    return slugs


async def find_post(session: AsyncSession, material: Material) -> Post | None:
    """Материал, который этот файл уже завёл, — по нынешнему адресу или прежнему.

    Прежний нужен ради переименования: у переехавшей статьи в файле стоит
    новый адрес, которого в базе ещё нет, а старый — в `redirect_from`. Без
    этого шага переименование заводило бы вторую статью вместо правки первой,
    и на сайте оказывались бы обе — старая по прежнему адресу и новая по
    нынешнему.
    """
    repo = PostRepository(session)
    found = await repo.get_by_slug(material.identifier, published_only=False)
    if found is not None:
        return found

    for slug in _former_slugs(material):
        moved = await repo.get_by_slug(slug, published_only=False)
        if moved is not None:
            log.info("post_found_by_former_slug", slug=slug, identifier=material.identifier)
            return moved
        post_id = await session.scalar(
            select(PostSlugHistory.post_id).where(PostSlugHistory.slug == slug),
        )
        if post_id is not None:
            return await repo.get_by_id(post_id)
    return None


async def apply_redirects(session: AsyncSession, material: Material, post: Post) -> None:
    """Превращает `redirect_from` в правила карты переезда.

    Прежний адрес в новой платформе живёт в истории слагов, а адрес старого
    сайта (`/gyustav-lebon-.../`) — только здесь: история хранит слаг, а не
    путь, и про старые адреса не знает ничего.
    """
    for article in material.articles:
        translation = post.translation(article.locale)
        slug = translation.slug if translation else post.slug
        target = public_path(article.locale, slug, category_of(material))
        await _clear_stale_rule(session, target)
        for raw in article.redirects:
            await _upsert_redirect(session, normalize_path(raw), target, article.path.name)
    await session.flush()


async def _clear_stale_rule(session: AsyncSession, target: str) -> None:
    """Снимает правило, уводящее с адреса, по которому теперь живёт страница.

    Иначе получилась бы цепочка: старый адрес ведёт на этот, а этот — дальше.
    """
    stale = await session.scalar(select(Redirect).where(Redirect.old_path == target))
    if stale is not None:
        await session.delete(stale)
        log.warning("redirect_rule_dropped", path=target)


async def _upsert_redirect(session: AsyncSession, old: str, target: str, source: str) -> None:
    """Заводит или поправляет одно правило переезда."""
    if old == target:
        return
    existing = await session.scalar(select(Redirect).where(Redirect.old_path == old))
    if existing is None:
        session.add(
            Redirect(
                old_path=old,
                new_path=target,
                status=_REDIRECT_STATUS,
                reason=f"публикация {source}",
            ),
        )
        log.info("redirect_rule_added", old=old, new=target)
        return
    if existing.new_path != target or existing.status != _REDIRECT_STATUS:
        existing.new_path = target
        existing.status = _REDIRECT_STATUS
        log.info("redirect_rule_updated", old=old, new=target)
