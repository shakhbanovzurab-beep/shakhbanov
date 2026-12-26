"""Фоновые задачи рекомендательной системы.

Обучение живёт в воркере: torch нужен только здесь. API получает результат
через ONNX-граф и эмбеддинги в Qdrant.
"""

from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

from qdrant_client.models import PointStruct
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.db import session_factory
from app.core.jobs import tracked
from app.core.logging import get_logger
from app.core.tasks import broker
from app.core.vectors import POSTS_COLLECTION, ensure_collections, get_qdrant
from app.features.posts.models import Post
from app.features.recsys.features import FeatureEncoder
from app.features.recsys.models import ModelVersion
from app.features.recsys.training import (
    MIN_SAMPLES_TO_TRAIN,
    TrainingDataBuilder,
    TrainingReport,
    compute_item_embeddings,
    export_user_tower_onnx,
    train_model,
)
from app.shared.enums import PostStatus

if TYPE_CHECKING:  # torch есть только в образе воркера
    from app.features.recsys.model import TwoTowerModel

log = get_logger(__name__)


def _load_trained_model(report: TrainingReport) -> "TwoTowerModel":
    """Восстанавливает обе башни из сохранённых чекпоинтов."""
    import torch  # noqa: PLC0415 — torch есть только в образе воркера

    from app.features.recsys.model import TwoTowerModel  # noqa: PLC0415

    model = TwoTowerModel(report.config)
    # weights_only=True запрещает исполнение кода при десериализации чекпоинта.
    user_state = torch.load(report.user_tower_path, weights_only=True)
    item_state = torch.load(report.item_tower_path, weights_only=True)
    model.user_tower.load_state_dict(user_state["state"])
    model.item_tower.load_state_dict(item_state["state"])
    return model


def _version_record(
    report: TrainingReport,
    encoder: FeatureEncoder,
    onnx_path: Path,
) -> ModelVersion:
    """Собирает запись версии вместе со словарями кодирования.

    Словари едут рядом с весами: сервинг обязан кодировать признаки ровно
    так же, как обучение, иначе выдача расходится молча.
    """
    return ModelVersion(
        version=report.version,
        is_active=True,
        embedding_dim=report.config.embedding_dim,
        user_tower_path=str(onnx_path),
        item_tower_path=report.item_tower_path,
        feature_spec={
            "category_vocab": encoder.category_vocab,
            "tag_vocab": encoder.tag_vocab,
            "post_vocab": encoder.post_vocab,
            "towers": report.config.to_dict(),
        },
        train_samples=report.samples,
        train_users=report.users,
        train_items=report.items,
        epochs=report.epochs,
        recall_at_10=report.recall_at_10,
        ndcg_at_10=report.ndcg_at_10,
        coverage=report.coverage,
        train_loss=report.train_loss,
        trained_at=datetime.now(UTC),
    )


@broker.task(task_name="recsys.train", schedule=[{"cron": "0 4 * * *"}])
@tracked("recsys.train")
async def train_two_tower() -> dict[str, object]:
    """Переобучает модель на накопленных взаимодействиях.

    Пока данных мало, задача осознанно ничего не делает: выдачу держит
    холодный старт, а обучение на шуме хуже его отсутствия.
    """
    async with session_factory() as session:
        builder = TrainingDataBuilder(session)
        encoder = await builder.build_vocabularies()
        samples = await builder.collect(encoder)

        if len(samples) < MIN_SAMPLES_TO_TRAIN:
            log.info("recsys_training_skipped", samples=len(samples))
            return {"trained": False, "samples": len(samples)}

        model_dir = Path(settings.recsys_model_dir)
        report = train_model(
            samples,
            encoder,
            model_dir,
            embedding_dim=settings.recsys_embedding_dim,
        )

        model = _load_trained_model(report)
        onnx_path = export_user_tower_onnx(model, model_dir / f"user_tower_{report.version}.onnx")

        posts = (
            await session.scalars(
                select(Post)
                .where(Post.status == PostStatus.PUBLISHED)
                .options(selectinload(Post.tags), selectinload(Post.translations)),
            )
        ).unique().all()
        await _upload_embeddings(
            compute_item_embeddings(model, encoder, list(posts)),
            {post.id: sorted(tr.locale.value for tr in post.translations) for post in posts},
            report.config.embedding_dim,
        )

        await session.execute(update(ModelVersion).values(is_active=False))
        session.add(_version_record(report, encoder, onnx_path))
        await session.commit()

    log.info(
        "recsys_trained",
        version=report.version,
        samples=report.samples,
        recall=report.recall_at_10,
    )
    return {
        "trained": True,
        "version": report.version,
        "samples": report.samples,
        "recall_at_10": report.recall_at_10,
    }


async def _upload_embeddings(
    embeddings: dict[UUID, list[float]],
    locales: dict[UUID, list[str]],
    dim: int,
) -> None:
    """Заливает эмбеддинги материалов в Qdrant пачками.

    Языки версий лежат в payload, чтобы отбор кандидатов шёл сразу по языку
    читателя: иначе пул ANN забивают материалы другой версии, и после отсева
    выдача оказывается короче запрошенной.
    """
    if not embeddings:
        return
    await ensure_collections(dim)
    points = [
        PointStruct(
            id=str(post_id),
            vector=vector,
            payload={"is_published": True, "locales": locales.get(post_id, [])},
        )
        for post_id, vector in embeddings.items()
    ]
    await get_qdrant().upsert(collection_name=POSTS_COLLECTION, points=points, wait=True)
    log.info("item_embeddings_uploaded", count=len(points))
