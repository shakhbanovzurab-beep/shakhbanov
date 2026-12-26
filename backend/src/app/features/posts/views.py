"""Представления материалов: ORM → схемы ответа на языке читателя."""

import json
from collections.abc import Iterable

from app.core.errors import NotFoundError
from app.features.posts.corrections import stored_correction
from app.features.posts.models import Post, PostTranslation
from app.features.posts.repository import PostRepository
from app.features.posts.schemas import (
    AuthorBrief,
    CategoryBrief,
    PostAudioRead,
    PostCard,
    PostDetail,
    PostStatsRead,
    SeriesBrief,
    TagBrief,
    TocItem,
)
from app.shared.enums import Locale


class PostViews:
    """Собирает карточки и страницы материалов; только версии на языке читателя."""

    @staticmethod
    def _version(post: Post, locale: Locale) -> PostTranslation:
        """Версия материала на языке читателя — и только она.

        Отката на другой язык нет: английская страница с русским текстом —
        дубль и ложный сигнал языка (STRATEGY D-05, T-60), а карточка на чужом
        языке в ленте — совет уйти туда, куда читатель не просил. Материал без
        версии на этом языке для читателя не существует, поэтому ответ тот же,
        что на несуществующий адрес.
        """
        translation = post.translation(locale)
        if translation is None:
            raise NotFoundError("У материала нет версии на этом языке")
        return translation

    def cards(self, posts: Iterable[Post], locale: Locale) -> list[PostCard]:
        """Карточки материалов, у которых есть версия на языке читателя.

        Выборки и так фильтруют по языку в запросе; здесь — последняя проверка
        перед ответом, которая не зависит от того, кто собирал материалы.
        """
        return [self.to_card(p, locale) for p in posts if p.translation(locale) is not None]

    def _category_brief(self, post: Post, locale: Locale) -> CategoryBrief | None:
        """Раздел на языке читателя."""
        if post.category is None:
            return None
        name = post.category.name_en if locale == Locale.EN else post.category.name_ru
        return CategoryBrief(
            id=post.category.id,
            slug=post.category.slug,
            name=name,
            accent_color=post.category.accent_color,
        )

    @staticmethod
    def _author_brief(post: Post, locale: Locale) -> AuthorBrief:
        """Карточка автора на языке читателя.

        Пустой перевод — не ошибка, а обычное состояние: он появляется только
        там, где его написали. В этом случае показывается основное значение,
        иначе английская страница осталась бы с пустым именем вместо русского.
        """
        author = post.author
        english = locale == Locale.EN
        return AuthorBrief(
            id=author.id,
            slug=author.slug,
            avatar_url=author.avatar_url,
            display_name=(author.display_name_en if english else None) or author.display_name,
            bio=(author.bio_en if english else None) or author.bio,
        )

    def _series_brief(
        self,
        post: Post,
        locale: Locale,
        total: int | None = None,
    ) -> SeriesBrief | None:
        """Серия на языке читателя."""
        if post.series is None:
            return None
        title = post.series.title_en if locale == Locale.EN else post.series.title_ru
        return SeriesBrief(
            id=post.series.id,
            slug=post.series.slug,
            title=title,
            position=post.series_position,
            total=total,
        )

    def to_card(self, post: Post, locale: Locale) -> PostCard:
        """Карточка материала для ленты и списков; без версии на языке — NotFoundError."""
        tr = self._version(post, locale)
        stats = (
            PostStatsRead.model_validate(post.stats) if post.stats is not None else PostStatsRead()
        )
        return PostCard(
            id=post.id,
            # Адрес языковой версии, а не опознаватель материала: карточка
            # рисует ссылку, и на английской странице она обязана вести на
            # английский адрес.
            slug=tr.slug,
            title=tr.title,
            lead=tr.lead,
            locale=tr.locale,
            category=self._category_brief(post, locale),
            series=self._series_brief(post, locale),
            cover_url=post.cover_url,
            published_at=post.published_at,
            reading_time_minutes=post.reading_time_minutes,
            difficulty=post.difficulty,
            is_new=PostRepository.is_new(post),
            stats=stats,
        )

    def to_detail(
        self,
        post: Post,
        locale: Locale,
        *,
        series_total: int | None = None,
        audio: PostAudioRead | None = None,
    ) -> PostDetail:
        """Полное представление страницы статьи вместе с SEO-полями."""
        tr = self._version(post, locale)
        toc = [TocItem.model_validate(item) for item in json.loads(tr.toc)] if tr.toc else []
        card = self.to_card(post, locale)
        if series_total is not None:
            card = card.model_copy(
                update={"series": self._series_brief(post, locale, series_total)},
            )
        tags = [
            TagBrief(id=t.id, slug=t.slug, name=t.name_en if locale == Locale.EN else t.name_ru)
            for t in post.tags
        ]
        return PostDetail(
            **card.model_dump(),
            body_html=tr.body_html,
            toc=toc,
            author=self._author_brief(post, locale),
            tags=tags,
            word_count=post.word_count,
            code_block_count=post.code_block_count,
            math_block_count=post.math_block_count,
            canonical_url=post.canonical_url,
            is_indexable=post.is_indexable,
            seo_title=tr.effective_seo_title,
            seo_description=tr.effective_seo_description,
            og_title=tr.og_title,
            og_description=tr.og_description,
            og_image_url=post.og_image_url,
            available_locales=[t.locale for t in post.translations],
            locale_slugs={t.locale: t.slug for t in post.translations},
            updated_at=post.updated_at,
            content_updated_at=post.content_updated_at,
            audio=audio,
            correction=stored_correction(tr),
        )
