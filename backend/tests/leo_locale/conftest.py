"""Языковая изоляция данных агента.

Читатель русской версии блога и читатель английской видят разные каталоги.
Это не перевод одного и того же: у версий разные адреса, разные заголовки и
разная история слагов, и материал, у которого нужной версии нет, для читателя
не существует вовсе. Агент — самое опасное место этого правила: он не просто
показывает карточку, а утверждает, что материал есть, ведёт к нему ссылкой и
цитирует его как прочитанное.

Проверяется поведение на границе: что инструменты не отдают чужую языковую
версию ни текстом, ни заголовком, ни слагом, и что отказ у материала без нужной
версии тот же самый, что у несуществующего слага, — иначе сам отказ сообщал бы
о существовании страницы, которой читателю не видно.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.blog_tools import build_toolbox
from app.features.leo.content import build_content_tools
from app.features.posts.models import Post, PostStats, PostTranslation
from app.models import Category, Series, User
from app.shared.content import parse_markdown
from app.shared.enums import Locale, PostStatus
from tests.conftest import make_post

RU_TOOLS = build_toolbox(Locale.RU, None)
EN_TOOLS = build_toolbox(Locale.EN, None)
RU_CONTENT = build_content_tools(Locale.RU)
EN_CONTENT = build_content_tools(Locale.EN)

BODY = "# Заголовок\n\nТекст материала.\n\n## Раздел\n\nЕщё текст.\n"


async def make_english_only(
    session: AsyncSession,
    author: User,
    *,
    slug: str,
    title: str,
    series: Series | None = None,
    series_position: int | None = None,
) -> Post:
    """Материал, у которого есть только английская версия.

    Фабрика из conftest всегда заводит русскую, а проверять надо именно
    односторонний материал: он и есть случай, в котором откат на другой язык
    когда-то показывал читателю чужую страницу.
    """
    parsed = parse_markdown(BODY, Locale.RU)
    post = Post(
        slug=slug,
        status=PostStatus.PUBLISHED,
        author_id=author.id,
        series_id=series.id if series else None,
        series_position=series_position,
        published_at=datetime.now(UTC),
        word_count=parsed.word_count,
        reading_time_minutes=parsed.reading_time_minutes,
    )
    post.translations.append(
        PostTranslation(
            locale=Locale.EN,
            slug=f"{slug}-en",
            title=title,
            lead=f"Lead of «{title}».",
            body_md=BODY,
            body_html=parsed.html,
            toc=None,
        ),
    )
    post.tags = []
    post.stats = PostStats()
    session.add(post)
    await session.commit()
    return post


@pytest.fixture
async def bilingual(session: AsyncSession, author: User, category: Category) -> Post:
    """Материал с обеими версиями: у каждой свой адрес."""
    return await make_post(
        session,
        author,
        slug="ponyatie-vektora",
        title_ru="Понятие вектора",
        title_en="What is a vector",
        category=category,
        body_md=BODY,
    )


@pytest.fixture
async def russian_only(session: AsyncSession, author: User, category: Category) -> Post:
    """Материал, которого в английской версии блога нет."""
    return await make_post(
        session,
        author,
        slug="lebon-psihologiya-narodov-i-mass",
        title_ru="Лебон. Психология народов и масс",
        category=category,
        body_md=BODY,
    )
