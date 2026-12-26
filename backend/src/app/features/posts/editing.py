"""Редакционная запись материала: адрес, тексты, публикация.

Чтение и запись разделены намеренно. Читающий сервис вызывается на каждой
странице блога и обязан оставаться тонким; запись случается несколько раз в
неделю, но тянет за собой разбор Markdown, подбор свободного адреса,
историю редиректов и рассылку факта публикации по индексам и кэшам.
"""

import json
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError, PermissionDeniedError
from app.core.logging import get_logger
from app.features.audio.reading import mark_stale
from app.features.posts.addresses import PostAddresses
from app.features.posts.corrections import stored_correction
from app.features.posts.models import Post, PostStats, PostTranslation
from app.features.posts.publishing import announce
from app.features.posts.repository import PostRepository
from app.features.posts.schemas import PostCreate, PostDetail, PostUpdate, TranslationWrite
from app.features.posts.service import PostService
from app.features.taxonomy.models import Tag
from app.features.users.models import User
from app.shared.content import ParsedContent, parse_markdown
from app.shared.enums import PostStatus
from app.shared.segmentation import segments_of

# Поля, которые переносятся из формы в материал как есть: ни одно из них не
# требует разбора, проверки на уникальность или побочных действий.
_PLAIN_FIELDS = (
    "category_id",
    "series_id",
    "series_position",
    "cover_url",
    "og_image_url",
    "canonical_url",
    "is_indexable",
    "scheduled_at",
)

log = get_logger(__name__)


class PostEditor(PostAddresses):
    """Создаёт и правит материалы вместе со всем, что тянет публикация."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = PostRepository(session)
        self._view = PostService(session)

    async def create(self, payload: PostCreate, actor: User) -> PostDetail:
        """Заводит материал целиком: адрес, тексты, теги и счётчики.

        Всё, что можно вывести из текста, выводится здесь, а не приезжает
        полем формы: HTML, оглавление, объём, время чтения и сложность —
        функции самого Markdown, и редактор не должен вводить их руками.

        Автор заводит черновик; сразу опубликовать его может редактор.
        """
        if not actor.is_editor and payload.status in {PostStatus.PUBLISHED, PostStatus.SCHEDULED}:
            raise PermissionDeniedError(
                "Публикацию выполняет редактор",
                code="not_editor",
            )
        post = Post(
            slug="",
            status=payload.status,
            author_id=actor.id,
            edited_by_id=actor.id,
            category_id=payload.category_id,
            series_id=payload.series_id,
            series_position=payload.series_position,
            cover_url=payload.cover_url,
            og_image_url=payload.og_image_url,
            canonical_url=payload.canonical_url,
            is_indexable=payload.is_indexable,
            scheduled_at=payload.scheduled_at,
        )
        # Запросы идут до `add`: пока материал не в сессии, autoflush не
        # пытается записать его с ещё пустым слагом.
        post.tags = await self._load_tags(payload.tag_ids)
        self._write_translations(post, payload.translations)
        # Новый материал написан целиком, поэтому дата содержания у него есть
        # с самого начала — иначе первая же публикация выглядела бы правкой.
        post.content_updated_at = datetime.now(UTC)
        post.slug = await self._free_slug(post, payload.slug, exclude_id=None)
        await self._sync_translation_slugs(post, payload.translations, exclude_id=None)
        self._mark_published(post, payload.status)
        post.stats = PostStats()

        self._session.add(post)
        await self._session.commit()
        return await self._finish(post.id)

    async def update(self, post_id: UUID, payload: PostUpdate, actor: User) -> PostDetail:
        """Правит материал и переносит прежний адрес в историю.

        Права проверяются здесь, а не только на маршруте. Прежде маршрут
        требовал редакцию и тут же выбрасывал пользователя в `_`, а редактор
        материала о нём не знал вовсе: любой автор мог переписать, снять с
        публикации, переименовать или переадресовать чужую статью — включая
        статью главного редактора, — и в базе не оставалось следа, кто это
        сделал.
        """
        post = await self._repo.get_by_id(post_id)
        if post is None:
            raise NotFoundError("Материал не найден")
        self._ensure_may_edit(post, actor)
        self._ensure_may_set_status(payload.status, post, actor)

        if payload.tag_ids is not None:
            post.tags = await self._load_tags(payload.tag_ids)
        if payload.translations is not None and self._write_translations(
            post,
            payload.translations,
        ):
            # Только правка текста двигает дату изменения. Смена тегов,
            # обложки или счётчиков — не редакционное событие.
            post.content_updated_at = datetime.now(UTC)
        if payload.translations is not None:
            await self._retire_audio(post)
        for field in _PLAIN_FIELDS:
            value = getattr(payload, field)
            if value is not None:
                setattr(post, field, value)

        if payload.slug is not None or payload.translations is not None:
            await self._rename(post, payload.slug)
            # Синхронизация идёт и без присланных текстов: переименование
            # материала обязано двигать адрес основной версии, иначе она
            # осталась бы жить по старому слагу, а редирект вёл бы на него же.
            await self._sync_translation_slugs(
                post,
                payload.translations or [],
                exclude_id=post.id,
            )
        if payload.status is not None:
            post.status = payload.status
            self._mark_published(post, payload.status)

        post.edited_by_id = actor.id
        await self._session.commit()
        return await self._finish(post.id)

    async def _retire_audio(self, post: Post) -> None:
        """Снимает с показа озвучку, слова под которой изменились.

        Звук не переписывается здесь и не ставится в очередь: синтез стоит
        денег и минут, а правка бывает и в одну букву, и во всю статью.
        Решение о пересборке принимает человек командой `voice.sh`; правка
        лишь честно сообщает, что действующая запись больше не соответствует
        тексту. Пересборка после этого переозвучит ровно изменившееся.
        """
        for translation in post.translations:
            texts = [item.text for item in segments_of(translation.body_html)]
            if await mark_stale(self._session, translation.id, texts):
                log.info("audio_retired", translation=str(translation.id))

    @staticmethod
    def _ensure_may_edit(post: Post, actor: User) -> None:
        """Свой материал правит автор, любой — редактор."""
        if actor.is_editor or post.author_id == actor.id:
            return
        raise PermissionDeniedError(
            "Править можно только свой материал",
            code="not_post_owner",
        )

    @staticmethod
    def _ensure_may_set_status(
        status: PostStatus | None,
        post: Post,
        actor: User,
    ) -> None:
        """Выпуск и снятие с публикации — право редактора, а не автора.

        Автор доводит черновик и отправляет его на выпуск; решение о том, что
        материал виден читателю, принимает редакция. Смена статуса своего
        черновика внутри неопубликованных состояний автору доступна: это его
        работа, а не выпуск.
        """
        if status is None or actor.is_editor:
            return
        released = {PostStatus.PUBLISHED, PostStatus.SCHEDULED}
        if status in released or post.status in released:
            raise PermissionDeniedError(
                "Публикацию и снятие с публикации выполняет редактор",
                code="not_editor",
            )

    # --- Внутреннее ---

    async def _finish(self, post_id: UUID) -> PostDetail:
        """Перечитывает материал после записи и рассылает факт публикации."""
        post = await self._repo.get_by_id(post_id)
        if post is None:  # pragma: no cover — материал только что сохранён
            raise NotFoundError("Материал не найден")
        await announce(post)
        # Редактору — основная версия: у материала, написанного только
        # по-английски, русской нет, а отката на другой язык витрина не делает.
        return self._view.to_detail(post, self._primary_locale(post).locale)

    def _write_translations(self, post: Post, incoming: list[TranslationWrite]) -> bool:
        """Пересобирает языковые версии и выведенные из текста признаки.

        Существующая версия правится на месте, а не удаляется и создаётся
        заново: пара «материал + язык» уникальна, и вставка новой строки до
        удаления старой упёрлась бы в это ограничение внутри одного flush.

        Возвращает признак содержательной правки — по нему двигается
        `content_updated_at`.
        """
        existing = {tr.locale: tr for tr in post.translations}
        parsed_all = {item.locale: parse_markdown(item.body_md, item.locale) for item in incoming}
        substantive = False

        for item in incoming:
            translation = existing.get(item.locale)
            if translation is None:
                translation = PostTranslation(locale=item.locale)
                post.translations.append(translation)
                substantive = True
            if self._fill_translation(translation, item, parsed_all[item.locale]):
                substantive = True

        arrived = {item.locale for item in incoming}
        for locale, translation in existing.items():
            if locale not in arrived:
                post.translations.remove(translation)
                substantive = True

        features = parsed_all[self._primary_locale(post).locale]
        post.word_count = features.word_count
        post.reading_time_minutes = features.reading_time_minutes
        post.code_block_count = features.code_block_count
        post.math_block_count = features.math_block_count
        post.image_count = features.image_count
        post.difficulty = features.difficulty
        return substantive

    @staticmethod
    def _fill_translation(
        translation: PostTranslation,
        payload: TranslationWrite,
        parsed: ParsedContent,
    ) -> bool:
        """Переносит поля формы и разбор Markdown; сообщает о правке содержания.

        Содержательным считается изменение заголовка, лида или тела. Правка
        только SEO-полей или og-заголовка меняет выдачу, но не сам материал:
        объявлять её новой датой изменения значило бы врать о свежести.
        """
        substantive = (
            translation.title != payload.title
            or translation.lead != payload.lead
            or translation.body_md != payload.body_md
            # Опровержение меняет то, что видит читатель, — это правка текста (N-02).
            or stored_correction(translation) != payload.correction
        )
        translation.title = payload.title
        translation.lead = payload.lead
        translation.body_md = payload.body_md
        translation.body_html = parsed.html
        translation.toc = json.dumps(parsed.toc_json(), ensure_ascii=False)
        translation.seo_title = payload.seo_title
        translation.seo_description = payload.seo_description
        translation.seo_keywords = payload.seo_keywords
        translation.og_title = payload.og_title
        translation.og_description = payload.og_description
        correction = payload.correction
        translation.correction_on = correction.on if correction else None
        translation.correction_wrong = correction.wrong if correction else None
        translation.correction_right = correction.right if correction else None
        return substantive

    async def _load_tags(self, tag_ids: list[UUID]) -> list[Tag]:
        """Теги по идентификаторам; несуществующий тег — ошибка, а не пропуск."""
        if not tag_ids:
            return []
        tags = list((await self._session.scalars(select(Tag).where(Tag.id.in_(tag_ids)))).all())
        if len(tags) != len(set(tag_ids)):
            raise NotFoundError("Указан несуществующий тег")
        return tags

    @staticmethod
    def _mark_published(post: Post, status: PostStatus) -> None:
        """Проставляет дату публикации при первом переходе в «опубликован»."""
        if status == PostStatus.PUBLISHED and post.published_at is None:
            post.published_at = datetime.now(UTC)
