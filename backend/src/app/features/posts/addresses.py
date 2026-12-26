"""Адрес материала при записи: свободный слаг, слаги языковых версий и переименование с историей."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.features.posts.models import Post, PostSlugHistory, PostTranslation
from app.features.posts.repository import PostRepository
from app.features.posts.schemas import TranslationWrite
from app.shared.enums import Locale, PostStatus
from app.shared.slugs import numbered_slug, slugify_title

# Сколько номерных вариантов адреса пробуется, прежде чем сдаться. Совпадение
# заголовков — событие редкое; сотня однотипных материалов означает, что
# заголовок ни о чём не говорит, и адрес надо задать руками.
_SLUG_ATTEMPTS = 100


class PostAddresses:
    """Подбирает свободные адреса и ведёт историю переименований."""

    _session: AsyncSession
    _repo: PostRepository

    @staticmethod
    def _primary_locale(post: Post) -> PostTranslation:
        """Языковая версия, задающая адрес и контентные признаки.

        Русская, если она есть: сайт живёт на русском, и адрес материала
        читается в первую очередь по-русски. Английский оригинал получает
        английский адрес — транслитерировать там нечего.
        """
        return post.translation(Locale.RU) or post.translations[0]

    async def _free_slug(
        self,
        post: Post,
        requested: str | None,
        *,
        exclude_id: UUID | None,
    ) -> str:
        """Свободный адрес: заданный редактором или выведенный из заголовка.

        Занятый адрес, введённый руками, — ошибка формы: подменять его
        номерным вариантом значит тихо опубликовать материал не там, куда
        целился редактор. Выведенный автоматически, наоборот, спокойно
        получает номер: совпали заголовки, а не намерения.
        """
        primary = self._primary_locale(post)
        base = requested or slugify_title(primary.title, primary.locale)
        return await self._available_slug(
            base,
            explicit=requested is not None,
            exclude_id=exclude_id,
        )

    async def _available_slug(
        self,
        base: str,
        *,
        explicit: bool,
        exclude_id: UUID | None,
    ) -> str:
        """Первый свободный адрес, начиная с предложенного."""
        if not await self._repo.slug_taken(base, exclude_id=exclude_id):
            return base
        if explicit:
            raise ConflictError(f"Адрес «{base}» уже занят")
        for suffix in range(2, _SLUG_ATTEMPTS + 2):
            candidate = numbered_slug(base, suffix)
            if not await self._repo.slug_taken(candidate, exclude_id=exclude_id):
                return candidate
        raise ConflictError(f"Не удалось подобрать свободный адрес для «{base}»")

    async def _sync_translation_slugs(
        self,
        post: Post,
        incoming: list[TranslationWrite],
        *,
        exclude_id: UUID | None,
    ) -> None:
        """Раздаёт языковым версиям их собственные адреса.

        Основная версия делит адрес с материалом: `posts.slug` остаётся
        опознавателем — он стоит в путях API, в тегах кэша и в ссылках
        писем, — и расхождение сделало бы каждую такую ссылку загадкой.

        Остальные версии получают адрес на своём языке. Английский слаг
        выводится из английского заголовка, а не транслитерацией русского:
        `lebon-psihologiya-narodov-i-mass` в англоязычной выдаче не даёт ни
        ключевого слова, ни темы — ни читателю, ни краулеру.

        Живой адрес сам собой не переписывается: у опубликованной версии он
        меняется только по прямому указанию редактора, иначе правка опечатки
        в заголовке уносила бы накопленный ссылочный вес.
        """
        primary = self._primary_locale(post).locale
        requested = {item.locale: item.slug for item in incoming}
        for translation in post.translations:
            if translation.locale == primary:
                translation.slug = post.slug
                continue
            wanted = requested.get(translation.locale)
            published = post.status == PostStatus.PUBLISHED
            if wanted is None and translation.slug and published:
                continue
            base = wanted or slugify_title(translation.title, translation.locale)
            if base == translation.slug:
                continue
            fresh = await self._available_slug(
                base,
                explicit=wanted is not None,
                exclude_id=exclude_id,
            )
            if fresh == translation.slug:
                continue
            if translation.slug and published:
                self._session.add(PostSlugHistory(post_id=post.id, slug=translation.slug))
            translation.slug = fresh

    async def _rename(self, post: Post, requested: str | None) -> None:
        """Меняет адрес материала, оставляя прежний в истории редиректов.

        Автоматический адрес переписывается только у неопубликованного
        материала: у живой статьи заголовок правят и ради опечатки, а
        менять из-за неё работающую ссылку — потеря ссылочного веса.
        """
        if requested is None and post.status == PostStatus.PUBLISHED:
            return
        fresh = await self._free_slug(post, requested, exclude_id=post.id)
        if fresh == post.slug:
            return
        if post.status == PostStatus.PUBLISHED:
            # Строка добавляется в сессию напрямую, а не через коллекцию
            # материала: обращение к `post.slug_history` подняло бы ленивую
            # загрузку всей истории, которая здесь никому не нужна.
            self._session.add(PostSlugHistory(post_id=post.id, slug=post.slug))
        post.slug = fresh
