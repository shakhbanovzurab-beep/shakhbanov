"""Индексация материалов для семантического поиска.

Чанки складываются в PostgreSQL, векторы — в Qdrant. Работа идёт фоновой
задачей, а не в запросе читателя: эмбеддинг статьи стоит секунд и денег.
"""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from qdrant_client.models import PointStruct
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.logging import get_logger
from app.core.vectors import POST_CHUNKS_COLLECTION, ensure_chunk_collection, get_qdrant
from app.features.leo.embeddings import EmbeddingClient
from app.features.posts.models import Post, PostTranslation
from app.features.search.chunking import Chunk, chunk_markdown
from app.features.search.models import PostChunk, chunk_point_id
from app.shared.enums import Locale, PostStatus

log = get_logger(__name__)

# Эмбеддинги уходят пачками: один запрос на статью вместо одного на чанк.
EMBED_BATCH_SIZE = 64


@dataclass(slots=True)
class IndexReport:
    """Итог индексации: по нему видно, за что заплатили."""

    posts: int = 0
    chunks: int = 0
    embedded: int = 0
    reused: int = 0
    removed: int = 0

    def merge(self, other: "IndexReport") -> None:
        """Складывает отчёт по одному материалу в общий."""
        self.posts += other.posts
        self.chunks += other.chunks
        self.embedded += other.embedded
        self.reused += other.reused
        self.removed += other.removed


def embedding_text(title: str, chunk: Chunk) -> str:
    """Текст, уходящий в эмбеддинг.

    Заголовок статьи и путь раздела приписываются к телу: без них абзац
    «Здесь всё наоборот» не несёт темы и даёт вектор ни о чём.
    """
    header = " / ".join(part for part in (title, chunk.heading_path) if part)
    return f"{header}\n\n{chunk.text}" if header else chunk.text


def content_hash(text: str) -> str:
    """Отпечаток содержимого чанка вместе с его заголовками.

    По нему видно, что чанк не изменился: правка одного абзаца не должна
    оплачивать переиндексацию всей статьи.
    """
    return hashlib.sha256(text.encode()).hexdigest()


class ChunkIndexer:
    """Пересобирает чанки материала и держит Qdrant в согласии с базой."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        embeddings: EmbeddingClient | None = None,
        model: str | None = None,
        qdrant: object | None = None,
    ) -> None:
        self._session = session
        self._embeddings = embeddings or EmbeddingClient()
        self._model = model or settings.leo_embedding_model
        self._qdrant = qdrant

    def _client(self) -> object:
        """Клиент векторного хранилища: переданный извне или общий."""
        return self._qdrant if self._qdrant is not None else get_qdrant()

    async def reindex_post(self, post_id: UUID, *, force: bool = False) -> IndexReport:
        """Пересобирает чанки одного материала.

        `force` игнорирует совпадение отпечатков и считает эмбеддинги заново —
        это нужно при смене модели, когда старые векторы несравнимы с новыми.
        """
        post = await self._session.scalar(
            select(Post)
            .where(Post.id == post_id)
            # Тело материала отложено по умолчанию — карточке ленты оно не
            # нужно. Индексатору нужно, поэтому отсрочка снимается явно.
            .options(selectinload(Post.translations).undefer(PostTranslation.body_md)),
        )
        if post is None or post.status != PostStatus.PUBLISHED:
            # Снятый с публикации материал уходит из выдачи целиком: черновик
            # не должен всплыть в ответе читателю.
            removed = await self.remove_post(post_id)
            return IndexReport(removed=removed)

        report = IndexReport(posts=1)
        for translation in post.translations:
            report.merge(await self._reindex_translation(post, translation, force=force))
        return report

    async def _reindex_translation(
        self,
        post: Post,
        translation: PostTranslation,
        *,
        force: bool,
    ) -> IndexReport:
        """Пересобирает чанки одной языковой версии материала."""
        locale = translation.locale
        chunks = chunk_markdown(translation.body_md)
        stored = {
            row.position: row
            for row in await self._session.scalars(
                select(PostChunk).where(
                    PostChunk.post_id == post.id,
                    PostChunk.locale == locale,
                ),
            )
        }

        report = IndexReport(chunks=len(chunks))
        pending: list[tuple[PostChunk, str]] = []

        for chunk in chunks:
            text = embedding_text(translation.title, chunk)
            digest = content_hash(text)
            row = stored.pop(chunk.position, None)
            unchanged = (
                row is not None
                and row.content_hash == digest
                and row.embedding_model == self._model
                and row.embedded_at is not None
            )
            if row is None:
                row = PostChunk(post_id=post.id, locale=locale, position=chunk.position)
                self._session.add(row)
            row.heading_path = chunk.heading_path
            row.text = chunk.text
            row.content_hash = digest
            if unchanged and not force:
                report.reused += 1
                continue
            pending.append((row, text))

        # Позиции, которых в новой нарезке уже нет: статья стала короче.
        report.removed = await self._drop(post.id, locale, list(stored))
        report.embedded = await self._embed(post, locale, pending)
        await self._session.flush()
        return report

    async def _embed(
        self,
        post: Post,
        locale: Locale,
        pending: list[tuple[PostChunk, str]],
    ) -> int:
        """Считает эмбеддинги и заливает точки в Qdrant.

        Отказ провайдера или хранилища не роняет индексацию: чанки уже лежат в
        PostgreSQL, полнотекстовый поиск от этого не страдает, а следующий
        запуск повторит попытку — `embedded_at` остаётся пустым.
        """
        if not pending:
            return 0

        done = 0
        for start in range(0, len(pending), EMBED_BATCH_SIZE):
            batch = pending[start : start + EMBED_BATCH_SIZE]
            try:
                vectors = await self._embeddings.embed([text for _, text in batch], self._model)
            except Exception as exc:  # noqa: BLE001 — провайдер волен упасть как угодно
                log.warning("chunk_embedding_failed", post=str(post.id), error=str(exc))
                return done
            if len(vectors) != len(batch):
                log.warning("chunk_embedding_short", expected=len(batch), got=len(vectors))
                return done

            points = [
                PointStruct(
                    id=chunk_point_id(post.id, locale, row.position),
                    vector=vector,
                    payload={
                        "post_id": str(post.id),
                        "slug": post.slug,
                        "locale": locale.value,
                        # Позиция нужна, чтобы по найденной точке достать из
                        # базы текст чанка: в Qdrant его копии нет.
                        "position": row.position,
                        # Фильтр по публикации обязателен: если удаление точек
                        # снятого материала не прошло, флаг всё равно прячет его.
                        "is_published": True,
                    },
                )
                for (row, _), vector in zip(batch, vectors, strict=True)
            ]
            try:
                if self._qdrant is None:
                    await ensure_chunk_collection(len(points[0].vector))  # type: ignore[arg-type]
                await self._client().upsert(  # type: ignore[attr-defined]
                    collection_name=POST_CHUNKS_COLLECTION,
                    points=points,
                    wait=True,
                )
            except Exception as exc:  # noqa: BLE001 — Qdrant волен быть недоступен
                log.warning("chunk_upsert_failed", post=str(post.id), error=str(exc))
                return done

            now = datetime.now(UTC)
            for row, _ in batch:
                row.embedding_model = self._model
                row.embedded_at = now
            done += len(batch)

        return done

    async def _drop(self, post_id: UUID, locale: Locale, positions: list[int]) -> int:
        """Убирает лишние чанки из базы и их точки из Qdrant."""
        if not positions:
            return 0
        await self._session.execute(
            delete(PostChunk).where(
                PostChunk.post_id == post_id,
                PostChunk.locale == locale,
                PostChunk.position.in_(positions),
            ),
        )
        await self._delete_points([chunk_point_id(post_id, locale, p) for p in positions])
        return len(positions)

    async def remove_post(self, post_id: UUID) -> int:
        """Снимает материал с индекса целиком: и чанки, и векторы."""
        rows = list(
            await self._session.scalars(
                select(PostChunk).where(PostChunk.post_id == post_id),
            ),
        )
        if not rows:
            return 0
        await self._delete_points([row.point_id() for row in rows])
        await self._session.execute(delete(PostChunk).where(PostChunk.post_id == post_id))
        await self._session.flush()
        return len(rows)

    async def _delete_points(self, point_ids: list[str]) -> None:
        """Удаляет точки из Qdrant, не роняя вызывающего при отказе."""
        if not point_ids:
            return
        try:
            await self._client().delete(  # type: ignore[attr-defined]
                collection_name=POST_CHUNKS_COLLECTION,
                points_selector=point_ids,
                wait=True,
            )
        except Exception as exc:  # noqa: BLE001 — Qdrant волен быть недоступен
            log.warning("chunk_delete_failed", count=len(point_ids), error=str(exc))

    async def reindex_all(self, *, force: bool = False) -> IndexReport:
        """Полная переиндексация: понадобится при смене модели эмбеддингов."""
        ids = list(
            await self._session.scalars(
                select(Post.id).where(Post.status == PostStatus.PUBLISHED),
            ),
        )
        total = IndexReport()
        for post_id in ids:
            total.merge(await self.reindex_post(post_id, force=force))
        log.info(
            "chunks_reindexed",
            posts=total.posts,
            chunks=total.chunks,
            embedded=total.embedded,
            reused=total.reused,
            force=force,
        )
        return total
