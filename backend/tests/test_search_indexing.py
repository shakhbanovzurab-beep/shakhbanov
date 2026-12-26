"""Индексация чанков: идемпотентность, экономия на неизменившемся, снятие с публикации."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.search.indexing import ChunkIndexer
from app.features.search.models import PostChunk, chunk_point_id
from app.models import Post, User
from app.shared.enums import Locale, PostStatus
from tests.conftest import make_post
from tests.search_fakes import FakeEmbeddings, FakeQdrant

BODY = (
    "Лид материала.\n\n"
    "## Постановка задачи\n\n" + ("Машинное обучение начинается с данных. " * 14) + "\n\n"
    "## Разложение\n\n" + ("SVD раскладывает матрицу на три множителя. " * 14)
)


@pytest.fixture
def qdrant() -> FakeQdrant:
    """Векторное хранилище в памяти."""
    return FakeQdrant()


@pytest.fixture
def embeddings() -> FakeEmbeddings:
    """Эмбеддер без сети."""
    return FakeEmbeddings()


def indexer(session: AsyncSession, embeddings: FakeEmbeddings, qdrant: FakeQdrant) -> ChunkIndexer:
    """Индексатор на заглушках."""
    return ChunkIndexer(session, embeddings=embeddings, qdrant=qdrant)


async def _count(session: AsyncSession) -> int:
    """Сколько чанков лежит в базе."""
    return int(await session.scalar(select(func.count()).select_from(PostChunk)) or 0)


async def test_indexing_stores_chunks_and_points(
    session: AsyncSession,
    author: User,
    embeddings: FakeEmbeddings,
    qdrant: FakeQdrant,
) -> None:
    post = await make_post(session, author, slug="svd", title_ru="SVD", body_md=BODY)

    report = await indexer(session, embeddings, qdrant).reindex_post(post.id)

    assert report.chunks == report.embedded > 0
    assert await _count(session) == report.chunks
    assert len(qdrant.points) == report.chunks


async def test_reindex_is_idempotent(
    session: AsyncSession,
    author: User,
    embeddings: FakeEmbeddings,
    qdrant: FakeQdrant,
) -> None:
    """Повторный запуск не плодит дубликаты и не платит за эмбеддинги заново."""
    post = await make_post(session, author, slug="svd", title_ru="SVD", body_md=BODY)
    first = await indexer(session, embeddings, qdrant).reindex_post(post.id)
    await session.commit()
    embeddings.calls.clear()

    second = await indexer(session, embeddings, qdrant).reindex_post(post.id)

    assert second.chunks == first.chunks
    assert second.embedded == 0
    assert second.reused == first.chunks
    assert embeddings.calls == []
    assert await _count(session) == first.chunks
    assert len(qdrant.points) == first.chunks


async def test_point_ids_are_deterministic(
    session: AsyncSession,
    author: User,
    embeddings: FakeEmbeddings,
    qdrant: FakeQdrant,
) -> None:
    """Идентификатор точки выводится из материала и позиции, а не случаен."""
    post = await make_post(session, author, slug="svd", title_ru="SVD", body_md=BODY)
    await indexer(session, embeddings, qdrant).reindex_post(post.id)

    expected = {chunk_point_id(post.id, Locale.RU, index) for index in range(len(qdrant.points))}

    assert set(qdrant.points) == expected


async def test_edit_reembeds_only_changed_chunk(
    session: AsyncSession,
    author: User,
    embeddings: FakeEmbeddings,
    qdrant: FakeQdrant,
) -> None:
    """Правка одного абзаца не должна переиндексировать статью целиком."""
    post = await make_post(session, author, slug="svd", title_ru="SVD", body_md=BODY)
    first = await indexer(session, embeddings, qdrant).reindex_post(post.id)
    await session.commit()
    embeddings.calls.clear()

    translation = post.translation(Locale.RU)
    assert translation is not None
    translation.body_md = BODY.replace("SVD раскладывает", "Разложение раскладывает")
    await session.commit()

    second = await indexer(session, embeddings, qdrant).reindex_post(post.id)

    assert second.embedded == 1
    assert second.reused == first.chunks - 1


async def test_shortened_article_drops_extra_chunks(
    session: AsyncSession,
    author: User,
    embeddings: FakeEmbeddings,
    qdrant: FakeQdrant,
) -> None:
    """Ставшая короче статья не оставляет за собой висящих чанков."""
    post = await make_post(session, author, slug="svd", title_ru="SVD", body_md=BODY)
    first = await indexer(session, embeddings, qdrant).reindex_post(post.id)
    await session.commit()

    translation = post.translation(Locale.RU)
    assert translation is not None
    translation.body_md = BODY.split("## Разложение", maxsplit=1)[0]
    await session.commit()

    second = await indexer(session, embeddings, qdrant).reindex_post(post.id)
    await session.commit()

    assert second.chunks < first.chunks
    assert await _count(session) == second.chunks
    assert len(qdrant.points) == second.chunks


async def test_unpublishing_removes_from_index(
    session: AsyncSession,
    author: User,
    embeddings: FakeEmbeddings,
    qdrant: FakeQdrant,
) -> None:
    """Снятый с публикации материал уходит и из базы чанков, и из Qdrant."""
    post = await make_post(session, author, slug="svd", title_ru="SVD", body_md=BODY)
    await indexer(session, embeddings, qdrant).reindex_post(post.id)
    await session.commit()

    post.status = PostStatus.DRAFT
    await session.commit()

    report = await indexer(session, embeddings, qdrant).reindex_post(post.id)
    await session.commit()

    assert report.removed > 0
    assert await _count(session) == 0
    assert qdrant.points == {}


async def test_force_reindex_recomputes_everything(
    session: AsyncSession,
    author: User,
    embeddings: FakeEmbeddings,
    qdrant: FakeQdrant,
) -> None:
    """Смена модели эмбеддингов требует пересчёта всех векторов."""
    post = await make_post(session, author, slug="svd", title_ru="SVD", body_md=BODY)
    first = await indexer(session, embeddings, qdrant).reindex_post(post.id)
    await session.commit()

    second = await indexer(session, embeddings, qdrant).reindex_post(post.id, force=True)

    assert second.embedded == first.chunks
    assert second.reused == 0


async def test_model_change_triggers_reembedding(
    session: AsyncSession,
    author: User,
    embeddings: FakeEmbeddings,
    qdrant: FakeQdrant,
) -> None:
    """Вектор чужой модели несравним с новым — такой чанк считается заново."""
    post = await make_post(session, author, slug="svd", title_ru="SVD", body_md=BODY)
    await ChunkIndexer(
        session,
        embeddings=embeddings,
        qdrant=qdrant,
        model="старая/модель",
    ).reindex_post(post.id)
    await session.commit()

    report = await indexer(session, embeddings, qdrant).reindex_post(post.id)

    assert report.reused == 0
    assert report.embedded == report.chunks


async def test_embedding_failure_keeps_chunks_in_postgres(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
) -> None:
    """Отказ провайдера не должен терять текст: полнотекстовый поиск живёт дальше."""
    post = await make_post(session, author, slug="svd", title_ru="SVD", body_md=BODY)

    report = await ChunkIndexer(
        session,
        embeddings=FakeEmbeddings(fail=True),
        qdrant=qdrant,
    ).reindex_post(post.id)
    await session.commit()

    assert report.embedded == 0
    assert report.chunks > 0
    assert await _count(session) == report.chunks
    assert qdrant.points == {}
    # Незалитые чанки узнаются по пустому embedded_at и будут повторены.
    unembedded = await session.scalar(
        select(func.count()).select_from(PostChunk).where(PostChunk.embedded_at.is_(None)),
    )
    assert unembedded == report.chunks


async def test_qdrant_failure_does_not_raise(
    session: AsyncSession,
    author: User,
    embeddings: FakeEmbeddings,
) -> None:
    """Недоступность Qdrant — повод для записи в лог, а не для падения задачи."""
    post = await make_post(session, author, slug="svd", title_ru="SVD", body_md=BODY)

    report = await ChunkIndexer(
        session,
        embeddings=embeddings,
        qdrant=FakeQdrant(fail=True),
    ).reindex_post(post.id)
    await session.commit()

    assert report.embedded == 0
    assert await _count(session) == report.chunks


async def test_reindex_all_covers_published_only(
    session: AsyncSession,
    author: User,
    embeddings: FakeEmbeddings,
    qdrant: FakeQdrant,
) -> None:
    await make_post(session, author, slug="live", title_ru="Живой", body_md=BODY)
    await make_post(
        session,
        author,
        slug="draft",
        title_ru="Черновик",
        body_md=BODY,
        status=PostStatus.DRAFT,
    )

    report = await indexer(session, embeddings, qdrant).reindex_all()

    assert report.posts == 1
    published = await session.scalars(select(Post.id).where(Post.status == PostStatus.PUBLISHED))
    indexed = await session.scalars(select(PostChunk.post_id).distinct())
    assert set(indexed) == set(published)


async def test_chunks_carry_current_model(
    session: AsyncSession,
    author: User,
    embeddings: FakeEmbeddings,
    qdrant: FakeQdrant,
) -> None:
    """По полю модели видно, что именно надо пересчитать при её смене."""
    post = await make_post(session, author, slug="svd", title_ru="SVD", body_md=BODY)
    await indexer(session, embeddings, qdrant).reindex_post(post.id)
    await session.commit()

    models = set(await session.scalars(select(PostChunk.embedding_model)))

    assert models == {settings.leo_embedding_model}
