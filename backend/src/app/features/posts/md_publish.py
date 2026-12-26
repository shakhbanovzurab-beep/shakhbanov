"""Запись материала из файла тем же PostEditor, что и админка: тексты, даты, рубрика, переезды."""

import sys
from datetime import UTC, datetime
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Реестр моделей: без него SQLAlchemy не связывает отношения между слайсами.
from app import models as _models  # noqa: F401
from app.core.db import session_factory
from app.core.logging import get_logger
from app.features.posts.corrections import correction_of, stored_correction
from app.features.posts.editing import PostEditor
from app.features.posts.md_files import Article, Material, as_date, public_path, slug_for
from app.features.posts.md_redirects import apply_redirects, find_post
from app.features.posts.md_strategy import cluster_position
from app.features.posts.models import Post, PostTranslation
from app.features.posts.publishing import affected_paths, cache_tags
from app.features.posts.repository import PostRepository
from app.features.posts.schemas import PostCreate, PostUpdate, TranslationWrite
from app.features.seo.indexnow.jobs import request_sync
from app.features.taxonomy.models import Category
from app.features.users.models import User
from app.shared.enums import Locale, PostStatus, UserRole
from app.shared.revalidate import revalidate_frontend

log = get_logger(__name__)


# Поля front matter, которые едут в языковую версию как есть.
_TRANSLATION_FIELDS: Final = (
    "seo_title",
    "seo_description",
    "seo_keywords",
    "og_title",
    "og_description",
)


# Поля материала, которые переносятся из заголовка основной версии как есть.
_POST_FIELDS: Final = ("cover_url", "og_image_url", "canonical_url")


def translation_of(article: Article, material: Material) -> TranslationWrite:
    """Собирает языковую версию из полей заголовка файла."""
    fields = {name: article.meta.get(name) for name in _TRANSLATION_FIELDS}
    return TranslationWrite(
        locale=article.locale,
        slug=slug_for(material, article),
        title=article.title,
        lead=str(article.meta.get("lead") or ""),
        body_md=article.body,
        correction=correction_of(article),
        **fields,
    )


def _kept(translation: PostTranslation) -> TranslationWrite:
    """Языковая версия, у которой нет файла, — переписывается сама в себя.

    Правка заменяет набор переводов целиком, поэтому версия, чей файл в этот
    запуск не попал, обязана приехать обратно нетронутой. Иначе публикация
    русского файла удаляла бы английскую страницу вместе с её адресом.
    """
    return TranslationWrite(
        locale=translation.locale,
        slug=translation.slug,
        title=translation.title,
        lead=translation.lead,
        body_md=translation.body_md,
        seo_title=translation.seo_title,
        seo_description=translation.seo_description,
        seo_keywords=translation.seo_keywords,
        og_title=translation.og_title,
        og_description=translation.og_description,
        correction=stored_correction(translation),
    )


def _translations(material: Material, post: Post | None) -> list[TranslationWrite]:
    """Все языковые версии материала: из файлов плюс уцелевшие из базы."""
    written = [translation_of(article, material) for article in material.articles]
    if post is None:
        return written
    arrived = {item.locale for item in written}
    return written + [_kept(item) for item in post.translations if item.locale not in arrived]


async def _editor(session: AsyncSession) -> User:
    """Редактор, от чьего имени идёт публикация.

    Берётся первый заведённый: у публикации из файла нет своего пользователя,
    а автором материала должен быть человек, а не команда.
    """
    found = (
        (
            await session.execute(
                select(User)
                .where(User.role.in_([UserRole.EDITOR, UserRole.ADMIN]))
                .order_by(User.created_at),
            )
        )
        .scalars()
        .first()
    )
    if found is None:
        raise ValueError("в базе нет ни редактора, ни администратора")
    return found


async def _category(session: AsyncSession, meta: dict[str, Any]) -> Category | None:
    """Раздел материала; заводится, если такого ещё нет.

    Список разделов закрыт (D-15, `CLUSTERS`): слаг из файла проверка уже
    сверила со списком, и запись в справочнике заводится при первой статье
    раздела. Место раздела на сайте — его место в списке. API для разделов
    нет намеренно: их заводит редакция, а не читатель.
    """
    slug = meta.get("category_slug")
    if not slug:
        return None
    found = (
        await session.execute(select(Category).where(Category.slug == slug))
    ).scalar_one_or_none()
    if found is not None:
        _rename_category(found, meta)
        return found

    position = cluster_position(slug)
    if position is None:
        positions = (await session.execute(select(Category.position))).scalars().all()
        position = max(positions, default=0) + 1
    created = Category(
        slug=slug,
        name_ru=meta.get("category", slug),
        name_en=meta.get("category_en", meta.get("category", slug)),
        position=position,
    )
    session.add(created)
    await session.flush()
    log.info("post_category_created", slug=slug)
    return created


def _rename_category(category: Category, meta: dict[str, Any]) -> None:
    """Переносит названия раздела из файла в справочник.

    Файл — источник истины и для раздела тоже. Без этого шага английское имя
    рубрики оставалось бы тем, каким его завела первая статья: у раздела
    «Аналитика», заведённого до появления поля `category_en`, английским
    названием стояло русское слово, и оно ехало в разметку и в хлебные
    крошки английской версии. Место раздела тоже приводится к списку D-15:
    раздел, заведённый до него, стоял там, куда его поставила первая статья.
    """
    name_ru = str(meta.get("category") or category.name_ru)
    name_en = str(meta.get("category_en") or name_ru)
    position = cluster_position(category.slug) or category.position
    if (category.name_ru, category.name_en, category.position) == (name_ru, name_en, position):
        return
    log.info(
        "post_category_renamed",
        slug=category.slug,
        name_ru=name_ru,
        name_en=name_en,
        position=position,
    )
    category.name_ru = name_ru
    category.name_en = name_en
    category.position = position


def _freshness_problems(material: Material, post: Post | None) -> list[str]:
    """Правка текста обязана двигать `updated`.

    Из этого поля берутся `lastmod` карты сайта и `dateModified` разметки.
    Текст, изменившийся под прежней датой, — это обещание поисковику, что
    страница не менялась, при изменившейся странице; Google перестаёт
    доверять `lastmod` на хосте, где такое случается.
    """
    if post is None or post.content_updated_at is None:
        return []
    recorded = post.content_updated_at.date()
    found = []
    for article in material.articles:
        existing = post.translation(article.locale)
        if existing is None or existing.body_md == article.body:
            continue
        updated = article.updated
        if updated is not None and updated < recorded:
            found.append(
                f"{article.path.name}: текст изменился, а updated {updated.isoformat()} "
                f"старше записанной даты правки {recorded.isoformat()}",
            )
    return found


async def _apply_dates(session: AsyncSession, post: Post, material: Material) -> None:
    """Проставляет даты, объявленные файлами: содержательной правки и выпуска.

    Дата правки у материала одна, а файлов у него два, поэтому берётся
    поздняя: правка английской версии — такая же правка материала, и
    объявлять страницу несвежей из-за того, что русский текст не трогали,
    значит врать в обратную сторону.
    """
    updated = max(
        (article.updated for article in material.articles if article.updated is not None),
        default=None,
    )
    if updated is not None:
        post.content_updated_at = datetime.combine(updated, datetime.min.time(), tzinfo=UTC)
    published = as_date(material.primary.meta.get("published"))
    if published is not None:
        post.published_at = datetime.combine(published, datetime.min.time(), tzinfo=UTC)
    await session.flush()


def _post_fields(material: Material) -> dict[str, Any]:
    """Поля материала целиком, заданные заголовком основной версии."""
    meta = material.primary.meta
    return {field: meta.get(field) for field in _POST_FIELDS}


async def publish(session: AsyncSession, material: Material) -> Post:
    """Заводит или обновляет один материал со всеми его языковыми версиями."""
    actor = await _editor(session)
    existing = await find_post(session, material)
    if existing is None and material.of(Locale.RU) is None and material.primary.meta.get("post"):
        # Английская версия сама по себе материалом не становится: адрес ей
        # достался бы от опознавателя, то есть от русского слага, и
        # английская страница поселилась бы по транслитерации.
        raise ValueError(
            f"{material.primary.path.name}: материала «{material.identifier}» в базе нет — "
            "сначала публикуется русская версия",
        )
    stale = _freshness_problems(material, existing)
    if stale:
        raise ValueError("\n".join(stale))

    category = await _category(session, material.primary.meta)
    translations = _translations(material, existing)
    editor = PostEditor(session)
    fields: dict[str, Any] = {
        "category_id": category.id if category else None,
        **_post_fields(material),
    }

    if existing is None:
        detail = await editor.create(
            PostCreate(
                slug=material.identifier,
                status=PostStatus.PUBLISHED,
                translations=translations,
                **fields,
            ),
            actor,
        )
        log.info("post_created", slug=material.identifier)
    else:
        detail = await editor.update(
            existing.id,
            PostUpdate(
                slug=material.identifier,
                status=PostStatus.PUBLISHED,
                translations=translations,
                **fields,
            ),
            actor,
        )
        log.info("post_updated", slug=material.identifier)

    saved = await PostRepository(session).get_by_id(detail.id)
    if saved is None:  # pragma: no cover — материал только что сохранён
        raise ValueError(f"{material.identifier}: материал исчез сразу после записи")
    await _apply_dates(session, saved, material)
    await apply_redirects(session, material, saved)
    return saved


async def run(materials: list[Material]) -> None:
    """Публикует материалы и печатает адреса, по которым они теперь живут."""
    async with session_factory() as session:
        published = []
        for material in materials:
            post = await publish(session, material)
            published.append(post)
            for translation in sorted(post.translations, key=lambda item: item.locale.value):
                category = post.category.slug if post.category is not None else None
                path = public_path(translation.locale, translation.slug, category)
                sys.stdout.write(f"{material.primary.path.name} → {path}\n")
        await session.commit()
        for post in published:
            await _refresh_pages(post)
        # Даты из файлов и правила переезда записаны только что, после
        # рассылки редактора: сверка, поставленная им, могла прочитать прежний
        # `lastmod`. Повторная постановка дешева — сверка идемпотентна.
        if published:
            await request_sync("publish_md")


async def _refresh_pages(post: Post) -> None:
    """Сбрасывает кэш страниц после записи, а не в середине неё.

    Рассылку факта публикации — IndexNow, кэш, переиндексацию — делает сам
    редактор материалов, но делает он её до того, как команда допишет даты и
    правила переезда. Между этими двумя моментами страница, собранная
    заново, взяла бы прежнюю дату правки и держала бы её до следующей
    публикации. Поисковикам отсюда ничего не шлётся: это делает сверка.
    """
    await revalidate_frontend(cache_tags(post), affected_paths(post), reason=f"publish:{post.slug}")
