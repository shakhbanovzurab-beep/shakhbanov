"""Фоновые задачи семантического индекса.

Индексация не идёт в запросе читателя: эмбеддинг статьи стоит секунд и денег.
Точка входа на публикацию — `reindex_post`, её вызывает тот, кто меняет
материал; ночной проход подбирает всё, что этот вызов пропустил.
"""

from uuid import UUID

from app.core.db import session_factory
from app.core.jobs import tracked
from app.core.logging import get_logger
from app.core.tasks import broker
from app.features.search.indexing import ChunkIndexer

log = get_logger(__name__)


@broker.task(task_name="search.reindex_post")
@tracked("search.reindex_post")
async def reindex_post(post_id: str) -> dict[str, object]:
    """Пересобирает индекс одного материала.

    Вызывается при публикации и правке. Снятый с публикации материал эта же
    задача убирает из индекса — отдельной задачи на удаление не нужно.
    """
    async with session_factory() as session:
        report = await ChunkIndexer(session).reindex_post(UUID(post_id))
        await session.commit()

    log.info(
        "search_post_reindexed",
        post=post_id,
        chunks=report.chunks,
        embedded=report.embedded,
        reused=report.reused,
        removed=report.removed,
    )
    return {
        "chunks": report.chunks,
        "embedded": report.embedded,
        "reused": report.reused,
        "removed": report.removed,
    }


@broker.task(task_name="search.reindex", schedule=[{"cron": "30 4 * * *"}])
@tracked("search.reindex")
async def reindex_stale() -> dict[str, object]:
    """Ночной проход по всем опубликованным материалам.

    Страховка от пропущенного вызова при публикации. Неизменившиеся чанки
    узнаются по отпечатку и заново не считаются, поэтому обычная ночь стоит
    ровно ноль запросов к провайдеру эмбеддингов.
    """
    async with session_factory() as session:
        report = await ChunkIndexer(session).reindex_all()
        await session.commit()
    return {
        "posts": report.posts,
        "chunks": report.chunks,
        "embedded": report.embedded,
        "reused": report.reused,
    }


@broker.task(task_name="search.reindex_all")
@tracked("search.reindex_all")
async def reindex_all(*, force: bool = True) -> dict[str, object]:
    """Полная переиндексация: нужна при смене модели эмбеддингов.

    Векторы разных моделей несравнимы между собой, поэтому пересчитываются все
    чанки, а не только изменившиеся.
    """
    async with session_factory() as session:
        report = await ChunkIndexer(session).reindex_all(force=force)
        await session.commit()
    return {"posts": report.posts, "chunks": report.chunks, "embedded": report.embedded}
