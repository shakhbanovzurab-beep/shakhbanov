"""Планы запросов на горячих путях.

Аудит нашёл четыре запроса, которые на двадцати материалах отвечают за
миллисекунды, а на ста тысячах становятся стеной. Проверять их на живом
объёме дорого, поэтому проверяется форма плана: последовательный просмотр
большой таблицы на публичном эндпоинте — это не «медленно», это способ занять
базу одним запросом.

Планировщик выбирает индекс, только когда видит, что таблица достаточно
велика, поэтому набор наполняется и анализируется. Подсказок вроде
`enable_seqscan = off` не даём: они доказали бы существование индекса, а не
то, что им пользуются.
"""

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Final

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.features.posts.models import Post, PostStats, PostTranslation
from app.features.posts.repository import PostRepository
from app.features.posts.schemas import PostListFilters
from app.features.taxonomy.models import Category, Tag
from app.features.users.models import User
from app.shared.enums import Locale, PostStatus, UserRole

# Набор общий на модуль, поэтому и цикл событий у фикстуры и тестов один:
# по умолчанию он создаётся на каждый тест, и модульная асинхронная фикстура
# оказалась бы привязана к уже закрытому циклу.
pytestmark = pytest.mark.asyncio(loop_scope="module")

# Сколько материалов достаточно, чтобы планировщик перестал считать таблицу
# крошечной. Больше не нужно: форма плана видна уже здесь, а время прогона
# теста — тоже ресурс.
SEEDED_POSTS: Final = 2_000
TAGS: Final = 40
# Сколько читателей завести: на пустой таблице пользователей планировщик
# выберет просмотр при любом индексе.
READERS: Final = 500
# Материалы с редким словом: предикат обязан быть избирательным.
RARE_MATCHES: Final = 5


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def seeded(postgres_dsn: str) -> AsyncIterator[AsyncSession]:
    """Набор, на котором планировщик выбирает индексы, а не просмотр."""
    engine = create_async_engine(postgres_dsn, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    async with factory() as session:
        # Читателей много: на пустой таблице планировщик выберет просмотр
        # независимо от того, есть индекс или нет, и проверка ничего не
        # докажет.
        crowd = [
            User(
                email=f"reader-{i}@example.com",
                display_name=f"Читатель {i}",
                slug=f"plans-reader-{i}",
                role=UserRole.READER,
            )
            for i in range(READERS)
        ]
        author = User(
            email="plans@example.com",
            display_name="Планы",
            slug="plans-author",
            role=UserRole.AUTHOR,
        )
        # Второй автор с горсткой материалов: выборка по нему избирательна, и
        # именно на такой планировщик обязан взять индекс.
        rare_author = User(
            email="rare@example.com",
            display_name="Редкий автор",
            slug="plans-rare-author",
            role=UserRole.AUTHOR,
        )
        category = Category(slug="plans", name_ru="ПЛАНЫ", name_en="PLANS")
        session.add_all([*crowd, author, rare_author, category])
        await session.flush()

        tags = [
            Tag(slug=f"plan-tag-{i}", name_ru=f"Тег {i}", name_en=f"Tag {i}")
            for i in range(TAGS)
        ]
        session.add_all(tags)
        await session.flush()

        now = datetime.now(UTC)
        for index in range(SEEDED_POSTS):
            # Редкое слово встречается в считаных материалах: на слове,
            # которое есть у всех, планировщик справедливо предпочтёт просмотр.
            rare = index < RARE_MATCHES
            post = Post(
                slug=f"plan-post-{index}",
                status=PostStatus.PUBLISHED,
                author_id=rare_author.id if rare else author.id,
                category_id=category.id,
                published_at=now,
            )
            post.translations.append(
                PostTranslation(
                    locale=Locale.RU,
                    slug=f"plan-post-{index}",
                    title=f"Материал номер {index} про временные ряды",
                    lead="Лид материала для проверки планов запросов.",
                    body_md=(
                        f"# Заголовок {index}\n\n"
                        + ("Гетероскедастичность ряда.\n" if rare else "Обычный текст.\n")
                    ),
                    body_html=f"<h1>Заголовок {index}</h1>",
                    toc=json.dumps([]),
                ),
            )
            post.stats = PostStats()
            post.tags = [tags[index % TAGS], tags[(index + 1) % TAGS]]
            session.add(post)
            if index % 500 == 0:
                await session.flush()
        await session.commit()
        await session.execute(text("ANALYZE"))
        await session.commit()

        try:
            yield session
        finally:
            # Набор общий на модуль и не должен утечь в остальные тесты.
            await session.execute(text("DELETE FROM posts WHERE slug LIKE 'plan-post-%'"))
            await session.execute(text("DELETE FROM tags WHERE slug LIKE 'plan-tag-%'"))
            await session.execute(text("DELETE FROM categories WHERE slug = 'plans'"))
            await session.execute(text("DELETE FROM users WHERE slug LIKE 'plans-%'"))
            await session.commit()
    await engine.dispose()


async def _plan(session: AsyncSession, sql: str) -> str:
    """План запроса одной строкой."""
    rows = await session.execute(text(f"EXPLAIN {sql}"))
    return "\n".join(str(row[0]) for row in rows)


def _assert_no_seq_scan(plan: str, table: str) -> None:
    """Последовательного просмотра указанной таблицы в плане быть не должно."""
    assert f"Seq Scan on {table}" not in plan, plan


async def test_tag_page_uses_the_tag_index(seeded: AsyncSession) -> None:
    """Страница тега идёт по индексу связей.

    `post_tags.tag_id` не был покрыт: первичный ключ — пара `(post_id, tag_id)`,
    и выборка по одному тегу просматривала таблицу связей целиком. На ста
    тысячах материалов это полмиллиона строк на каждую страницу тега.
    """
    plan = await _plan(
        seeded,
        """
        SELECT p.id FROM posts p
        JOIN post_tags pt ON pt.post_id = p.id
        JOIN tags t ON t.id = pt.tag_id
        WHERE t.slug = 'plan-tag-3' AND p.status = 'published'
        LIMIT 20
        """,
    )

    _assert_no_seq_scan(plan, "post_tags")


async def test_author_page_uses_the_author_index(seeded: AsyncSession) -> None:
    """Страница автора не считает материалы просмотром всей таблицы."""
    plan = await _plan(
        seeded,
        """
        SELECT count(*) FROM posts
        WHERE author_id = (SELECT id FROM users WHERE slug = 'plans-rare-author')
          AND status = 'published'
        """,
    )

    _assert_no_seq_scan(plan, "posts")


async def test_related_candidates_come_from_the_index(seeded: AsyncSession) -> None:
    """Перелинковка отбирает кандидатов, а не ранжирует весь каталог.

    Прежняя версия ставила коррелированный подзапрос в `ORDER BY`: PostgreSQL
    обязан вычислить его для каждой строки-кандидата, прежде чем сортировать,
    поэтому `LIMIT` не отсекал ничего. Запрос выполнялся на каждом просмотре
    статьи — самом частом типе страницы на сайте.
    """
    plan = await _plan(
        seeded,
        """
        SELECT pt.post_id, count(*) AS shared
        FROM post_tags pt
        WHERE pt.tag_id IN (
            SELECT id FROM tags WHERE slug IN ('plan-tag-1', 'plan-tag-2')
        )
        GROUP BY pt.post_id
        ORDER BY shared DESC
        LIMIT 16
        """,
    )

    _assert_no_seq_scan(plan, "post_tags")


async def test_list_search_is_indexable_and_the_old_shape_was_not(
    seeded: AsyncSession,
) -> None:
    """Поиск в списке материалов идёт по GIN, а не подстрокой.

    Проверяется свойство запроса, а не решение планировщика: на двух тысячах
    строк он вправе выбрать просмотр, потому что таблица помещается в
    несколько сотен страниц. Важно другое — способен ли индекс обслужить
    предикат вообще. У `search_vector @@ tsquery` способен, у `ILIKE '%…%'`
    не способен ни при каком объёме: ведущий подстановочный знак делает
    предикат неиндексируемым по построению.

    На публичном эндпоинте без аутентификации и без ограничения частоты вторая
    форма была однострочным способом занять базу.
    """
    await seeded.execute(text("SET LOCAL enable_seqscan = off"))

    indexable = await _plan(
        seeded,
        """
        SELECT tr.post_id FROM post_translations tr
        WHERE tr.search_vector @@ websearch_to_tsquery('russian', 'гетероскедастичность')
        LIMIT 20
        """,
    )
    substring = await _plan(
        seeded,
        """
        SELECT tr.post_id FROM post_translations tr
        WHERE tr.title ILIKE '%гетероскедастичность%'
        LIMIT 20
        """,
    )
    await seeded.rollback()

    assert "ix_post_translations_search_vector" in indexable, indexable
    assert "ix_post_translations_search_vector" not in substring, substring


async def test_login_lookup_uses_the_functional_index(seeded: AsyncSession) -> None:
    """Вход идёт по индексу нормализованного адреса."""
    plan = await _plan(
        seeded,
        "SELECT id FROM users WHERE lower(email) = 'plans@example.com'",
    )

    assert "ix_users_email_lower" in plan, plan


async def test_card_query_does_not_read_article_bodies(seeded: AsyncSession) -> None:
    """Лента не тянет тело материала.

    На стенде одна строка перевода весит около сорока трёх килобайт, а карточке
    нужны заголовок и лид: запрос сотни карточек доставал из базы четыре
    мегабайта текста, чтобы выбросить его сразу после чтения двух полей.
    """
    # Карта идентичности хранит объекты, созданные фикстурой, со всеми полями:
    # без сброса проверялось бы состояние сессии, а не форма запроса.
    seeded.expunge_all()

    rows, _ = await PostRepository(seeded).list_published(
        PostListFilters(),
        Locale.RU,
        limit=50,
        offset=0,
    )

    assert rows
    translation = rows[0].translations[0]
    unloaded = translation.__dict__.keys()
    assert "body_md" not in unloaded, "тело материала попало в запрос карточек"
    assert "body_html" not in unloaded, "готовый HTML попал в запрос карточек"
