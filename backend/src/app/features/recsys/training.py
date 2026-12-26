"""Обучение двухбашенной модели: выборка, цикл, офлайн-метрики, экспорт.

Модуль запускается в воркере (extra `ml`), а не в API: torch нужен только
здесь. В прод уезжают ONNX-граф user-башни и эмбеддинги материалов в Qdrant.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final
from uuid import UUID

import torch
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from torch import Tensor
from torch.utils.data import DataLoader, Dataset

from app.core.logging import get_logger
from app.features.events.models import UserPostInteraction, UserProfileFeature
from app.features.posts.models import Post
from app.features.recsys.features import MAX_HISTORY, FeatureEncoder
from app.features.recsys.model import TowerConfig, TwoTowerModel, sampled_softmax_loss
from app.features.taxonomy.models import Category, Tag
from app.shared.enums import PostStatus

log = get_logger(__name__)

MAX_TAGS_PER_ITEM: Final = 8
MIN_SAMPLES_TO_TRAIN: Final = 200
DEFAULT_EPOCHS: Final = 12
DEFAULT_BATCH_SIZE: Final = 256
PAD: Final = 0


@dataclass(slots=True)
class Sample:
    """Одна обучающая пара «читатель × материал»."""

    user_dense: list[float]
    user_history: list[int]
    item_dense: list[float]
    item_category: int
    item_tags: list[int]
    label: float


@dataclass(slots=True)
class TrainingReport:
    """Итог обучения — уходит в таблицу версий модели."""

    version: str
    samples: int
    users: int
    items: int
    epochs: int
    train_loss: float
    recall_at_10: float
    ndcg_at_10: float
    coverage: float
    user_tower_path: str
    item_tower_path: str
    config: TowerConfig


def _pad(values: list[int], size: int) -> list[int]:
    """Дополняет последовательность нулями до фиксированной длины."""
    return (values + [PAD] * size)[:size]


class InteractionDataset(Dataset[Sample]):
    """Обёртка над списком пар для DataLoader."""

    def __init__(self, samples: list[Sample]) -> None:
        self._samples = samples

    def __len__(self) -> int:
        """Число обучающих пар."""
        return len(self._samples)

    def __getitem__(self, index: int) -> Sample:
        """Пара по индексу."""
        return self._samples[index]


def collate(batch: list[Sample]) -> tuple[Tensor, Tensor, Tensor, Tensor, Tensor, Tensor]:
    """Складывает список пар в тензоры батча."""
    return (
        torch.tensor([s.user_dense for s in batch], dtype=torch.float32),
        torch.tensor([_pad(s.user_history, MAX_HISTORY) for s in batch], dtype=torch.long),
        torch.tensor([s.item_dense for s in batch], dtype=torch.float32),
        torch.tensor([s.item_category for s in batch], dtype=torch.long),
        torch.tensor([_pad(s.item_tags, MAX_TAGS_PER_ITEM) for s in batch], dtype=torch.long),
        torch.tensor([s.label for s in batch], dtype=torch.float32),
    )


class TrainingDataBuilder:
    """Читает БД и собирает обучающую выборку вместе со словарями."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def build_vocabularies(self) -> FeatureEncoder:
        """Строит словари разделов, тегов и материалов.

        Индекс 0 зарезервирован под паддинг и неизвестное значение, поэтому
        нумерация начинается с единицы.
        """
        categories = (await self._session.scalars(select(Category.slug))).all()
        tags = (await self._session.scalars(select(Tag.slug))).all()
        posts = (await self._session.scalars(select(Post.id))).all()
        return FeatureEncoder(
            category_vocab={slug: i + 1 for i, slug in enumerate(sorted(categories))},
            tag_vocab={slug: i + 1 for i, slug in enumerate(sorted(tags))},
            post_vocab={str(pid): i + 1 for i, pid in enumerate(posts)},
        )

    async def collect(self, encoder: FeatureEncoder) -> list[Sample]:
        """Собирает пары с ненулевым откликом: нули ничему не учат."""
        posts = (
            await self._session.scalars(
                select(Post)
                .where(Post.status == PostStatus.PUBLISHED)
                .options(selectinload(Post.tags)),
            )
        ).unique().all()
        item_features = {post.id: encoder.encode_item(post) for post in posts}

        profiles = (await self._session.scalars(select(UserProfileFeature))).all()
        user_features = {p.user_id: encoder.encode_user(p) for p in profiles}

        interactions = (
            await self._session.scalars(
                select(UserPostInteraction).where(UserPostInteraction.engagement_score > 0.0),
            )
        ).all()

        samples: list[Sample] = []
        for row in interactions:
            item = item_features.get(row.post_id)
            user = user_features.get(row.user_id)
            if item is None or user is None:
                continue
            samples.append(
                Sample(
                    user_dense=user.values,
                    user_history=user.history_item_ids,
                    item_dense=item.values,
                    item_category=item.category_id,
                    item_tags=item.tag_ids,
                    label=row.engagement_score,
                ),
            )
        return samples


def _split(samples: list[Sample], holdout: float = 0.1) -> tuple[list[Sample], list[Sample]]:
    """Отделяет валидацию: метрики считаются на невиденных парах."""
    cut = max(1, int(len(samples) * (1.0 - holdout)))
    return samples[:cut], samples[cut:]


@torch.no_grad()
def evaluate(
    model: TwoTowerModel,
    samples: list[Sample],
    k: int = 10,
) -> tuple[float, float, float]:
    """Recall@k, nDCG@k и покрытие каталога на отложенной выборке."""
    if not samples:
        return 0.0, 0.0, 0.0
    model.eval()
    user_dense, history, item_dense, category, tags, _ = collate(samples)
    user_emb, item_emb = model(user_dense, history, item_dense, category, tags)
    scores = user_emb @ item_emb.transpose(0, 1)

    size = scores.size(0)
    top = scores.topk(min(k, size), dim=1).indices
    truth = torch.arange(size).unsqueeze(1)
    hits = (top == truth)

    recall = hits.any(dim=1).float().mean().item()
    ranks = hits.float().argmax(dim=1)
    gains = torch.where(hits.any(dim=1), 1.0 / torch.log2(ranks.float() + 2.0), torch.zeros(size))
    ndcg = gains.mean().item()
    coverage = len(set(top.flatten().tolist())) / size
    return recall, ndcg, coverage


def train_model(
    samples: list[Sample],
    encoder: FeatureEncoder,
    output_dir: Path,
    *,
    embedding_dim: int = 256,
    epochs: int = DEFAULT_EPOCHS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    learning_rate: float = 1e-3,
) -> TrainingReport:
    """Обучает модель и сохраняет обе башни на диск."""
    if len(samples) < MIN_SAMPLES_TO_TRAIN:
        raise ValueError(
            f"Недостаточно данных для обучения: {len(samples)} пар "
            f"при минимуме {MIN_SAMPLES_TO_TRAIN}",
        )

    config = TowerConfig(
        user_dim=encoder.user_dim,
        item_dim=encoder.item_dim,
        embedding_dim=embedding_dim,
        num_categories=max(2, len(encoder.category_vocab) + 1),
        num_tags=max(2, len(encoder.tag_vocab) + 1),
        num_items=max(2, len(encoder.post_vocab) + 1),
    )
    model = TwoTowerModel(config)
    optimiser = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=1e-4)

    train_set, holdout = _split(samples)
    loader: DataLoader[Sample] = DataLoader(
        InteractionDataset(train_set),
        batch_size=batch_size,
        shuffle=True,
        collate_fn=collate,
        drop_last=len(train_set) > batch_size,
    )

    last_loss = 0.0
    for epoch in range(epochs):
        model.train()
        total, batches = 0.0, 0
        for user_dense, history, item_dense, category, tags, labels in loader:
            optimiser.zero_grad()
            user_emb, item_emb = model(user_dense, history, item_dense, category, tags)
            loss = sampled_softmax_loss(model.logits(user_emb, item_emb), labels)
            loss.backward()  # type: ignore[no-untyped-call]
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=5.0)
            optimiser.step()
            total += loss.item()
            batches += 1
        last_loss = total / max(1, batches)
        log.info("recsys_epoch", epoch=epoch + 1, loss=round(last_loss, 4))

    recall, ndcg, coverage = evaluate(model, holdout or train_set[:batch_size])

    version = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    output_dir.mkdir(parents=True, exist_ok=True)
    user_path = output_dir / f"user_tower_{version}.pt"
    item_path = output_dir / f"item_tower_{version}.pt"
    torch.save({"state": model.user_tower.state_dict(), "config": config.to_dict()}, user_path)
    torch.save({"state": model.item_tower.state_dict(), "config": config.to_dict()}, item_path)

    return TrainingReport(
        version=version,
        samples=len(samples),
        users=len({tuple(s.user_dense) for s in samples}),
        items=len({(s.item_category, tuple(s.item_dense)) for s in samples}),
        epochs=epochs,
        train_loss=round(last_loss, 6),
        recall_at_10=round(recall, 4),
        ndcg_at_10=round(ndcg, 4),
        coverage=round(coverage, 4),
        user_tower_path=str(user_path),
        item_tower_path=str(item_path),
        config=config,
    )


def export_user_tower_onnx(model: TwoTowerModel, destination: Path) -> Path:
    """Экспортирует user-башню в ONNX: API считает вектор без torch."""
    model.eval()
    dummy_dense = torch.zeros(1, model.config.user_dim, dtype=torch.float32)
    dummy_history = torch.zeros(1, MAX_HISTORY, dtype=torch.long)
    destination.parent.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(
        model.user_tower,
        (dummy_dense, dummy_history),
        str(destination),
        input_names=["dense", "history"],
        output_names=["embedding"],
        dynamic_axes={
            "dense": {0: "batch"},
            "history": {0: "batch"},
            "embedding": {0: "batch"},
        },
        opset_version=17,
    )
    return destination


@torch.no_grad()
def compute_item_embeddings(
    model: TwoTowerModel,
    encoder: FeatureEncoder,
    posts: list[Post],
) -> dict[UUID, list[float]]:
    """Считает эмбеддинги материалов для загрузки в Qdrant."""
    if not posts:
        return {}
    model.eval()
    features = [encoder.encode_item(post) for post in posts]
    dense = torch.tensor([f.values for f in features], dtype=torch.float32)
    category = torch.tensor([f.category_id for f in features], dtype=torch.long)
    tags = torch.tensor(
        [_pad(f.tag_ids, MAX_TAGS_PER_ITEM) for f in features],
        dtype=torch.long,
    )
    embeddings = model.item_tower(dense, category, tags)
    return {post.id: embeddings[i].tolist() for i, post in enumerate(posts)}
