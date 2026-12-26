"""Наполнение базы демонстрационным контентом.

Материалы взяты из прототипа блога: они дают реалистичную
картину лент, разделов и серий до переноса настоящего блога.
"""

import asyncio
import json
import random  # nosec B311 — генерирует правдоподобные счётчики демо-контента, не секреты
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select

# Реестр моделей: без него SQLAlchemy не может связать отношения между
# слайсами и падает при первом же запросе.
from app import models as _models  # noqa: F401
from app.core.db import session_factory
from app.core.logging import configure_logging, get_logger
from app.core.security import hash_password_sync
from app.features.comments.models import Comment
from app.features.comments.moderation import review
from app.features.posts.models import Post, PostStats, PostTranslation
from app.features.recsys.models import RankingConfig, SurfaceConfig
from app.features.taxonomy.models import Category, Series, Tag
from app.features.users.models import User, UserSettings
from app.seed_content import CATEGORIES, COMMENTS, POSTS, SECTION_COUNTS, SECTIONS, SERIES, TAGS
from app.shared.content import parse_markdown, render_user_markdown
from app.shared.enums import Locale, ModerationStatus, PostStatus, RecSurface, UserRole
from app.shared.slugs import slugify_title

log = get_logger(__name__)


def _build_body(index: int, lead: str) -> str:
    """Собирает текст материала из разделов — разной длины у разных постов.

    Сдвиг начала не даёт соседним материалам открываться одним и тем же
    разделом, а число разделов не превышает их запаса, поэтому внутри одного
    текста повторов не возникает.
    """
    count = SECTION_COUNTS[index % len(SECTION_COUNTS)]
    offset = (index * 5) % len(SECTIONS)
    chosen = [SECTIONS[(offset + step) % len(SECTIONS)] for step in range(count)]
    return "\n\n".join([lead, *chosen])


def _build_post(
    index: int,
    entry: tuple[str, str, str, str],
    *,
    author_id: UUID,
    categories: dict[str, Category],
    series: dict[str, Series],
    tags: list[Tag],
    series_positions: dict[str, int],
    now: datetime,
) -> Post:
    """Собирает один материал вместе с переводом, тегами и счётчиками."""
    title, lead, category_slug, series_slug = entry
    body = _build_body(index, lead)
    parsed = parse_markdown(body, Locale.RU)
    slug = slugify_title(title, Locale.RU, limit=90)

    post = Post(
        slug=slug,
        status=PostStatus.PUBLISHED,
        author_id=author_id,
        category_id=categories[category_slug].id,
        published_at=now - timedelta(days=index * 6 + 1),
        word_count=parsed.word_count,
        reading_time_minutes=parsed.reading_time_minutes,
        code_block_count=parsed.code_block_count,
        math_block_count=parsed.math_block_count,
        difficulty=parsed.difficulty,
    )
    if series_slug:
        position = series_positions.get(series_slug, 0) + 1
        series_positions[series_slug] = position
        post.series_id = series[series_slug].id
        post.series_position = position

    post.translations.append(
        PostTranslation(
            locale=Locale.RU,
            slug=slug,
            title=title,
            lead=lead,
            body_md=body,
            body_html=parsed.html,
            toc=json.dumps(parsed.toc_json(), ensure_ascii=False),
            seo_description=lead,
        ),
    )
    post.tags = random.sample(tags, k=random.randint(1, 3))  # nosec B311
    # Счётчики стартуют с нуля: любое число на карточке — след реального
    # читателя, а не украшение демо-выгрузки.
    post.stats = PostStats()
    return post


def _build_comment(post_id: UUID, entry: tuple[str, str]) -> Comment:
    """Создаёт одобренный комментарий с оценками автопроверки."""
    name, text = entry
    verdict = review(text)
    return Comment(
        post_id=post_id,
        guest_name=name,
        body_md=text,
        body_html=render_user_markdown(text),
        status=ModerationStatus.APPROVED,
        ai_spam_score=verdict.spam_score,
        ai_toxicity_score=verdict.toxicity_score,
        ai_verdict=verdict.verdict,
    )


def _build_author() -> User:
    """Аккаунт автора блога."""
    author = User(
        email="zurab@shakhbanov.org",
        password_hash=hash_password_sync("change-me-after-first-login"),
        display_name="Зураб Шахбанов",
        slug="zurab",
        role=UserRole.ADMIN,
        bio=(
            "Data scientist. Разбираю статьи, пишу код, проверяю гипотезы "
            "на своих данных — и рассказываю, что из этого работает."
        ),
        email_verified_at=datetime.now(UTC),
    )
    author.settings = UserSettings()
    return author


async def seed() -> None:
    """Заполняет пустую базу демонстрационным контентом.

    Повторный запуск ничего не делает: сценарий рассчитан на пустую базу и
    не должен затирать настоящие материалы после переноса блога.
    """
    configure_logging()
    random.seed(42)

    async with session_factory() as session:
        existing = await session.scalar(select(func.count()).select_from(Post))
        if existing:
            log.info("seed_skipped", reason="база уже содержит материалы", posts=existing)
            return

        author = _build_author()
        session.add(author)

        categories = {
            slug: Category(slug=slug, name_ru=ru, name_en=en, position=index)
            for index, (slug, ru, en) in enumerate(CATEGORIES)
        }
        series = {
            slug: Series(slug=slug, title_ru=ru, title_en=en, position=index)
            for index, (slug, ru, en) in enumerate(SERIES)
        }
        tags = [Tag(slug=slug, name_ru=name, name_en=name) for slug, name in TAGS]
        session.add_all([*categories.values(), *series.values(), *tags])
        await session.flush()

        series_positions: dict[str, int] = {}
        now = datetime.now(UTC)

        for index, entry in enumerate(POSTS):
            post = _build_post(
                index,
                entry,
                author_id=author.id,
                categories=categories,
                series=series,
                tags=tags,
                series_positions=series_positions,
                now=now,
            )
            session.add(post)
            await session.flush()

            if index < len(COMMENTS):
                session.add(_build_comment(post.id, COMMENTS[index]))
                post.stats.comments = 1

        # Конфигурацию ранжирования и поверхности API создаёт сам при первом
        # обращении, поэтому добавляем только недостающие записи.
        if not await session.scalar(select(RankingConfig.id).limit(1)):
            session.add(RankingConfig(is_active=True, name="default"))

        known = set(
            (await session.scalars(select(SurfaceConfig.surface))).all(),
        )
        session.add_all(
            [SurfaceConfig(surface=surface) for surface in RecSurface if surface not in known],
        )

        await session.commit()
        log.info("seed_done", posts=len(POSTS), categories=len(CATEGORIES), series=len(SERIES))


def main() -> None:
    """Точка входа: `python -m app.seed`."""
    asyncio.run(seed())


if __name__ == "__main__":
    main()
