"""Пайплайн обучения: сборка выборки, словари, метрики, экспорт."""

from pathlib import Path

import numpy as np
import onnxruntime as ort
import pytest
import torch
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.events.models import UserPostInteraction, UserProfileFeature
from app.features.recsys.features import MAX_HISTORY, FeatureEncoder
from app.features.recsys.model import TowerConfig, TwoTowerModel
from app.features.recsys.training import (
    MAX_TAGS_PER_ITEM,
    MIN_SAMPLES_TO_TRAIN,
    Sample,
    TrainingDataBuilder,
    _pad,
    collate,
    compute_item_embeddings,
    evaluate,
    export_user_tower_onnx,
    train_model,
)
from app.models import Category, Tag, User
from app.shared.enums import DeviceType, Locale, PostStatus
from tests.conftest import make_post


def make_encoder() -> FeatureEncoder:
    """Кодировщик со словарями, покрывающими идентификаторы тестовых пар."""
    return FeatureEncoder(
        category_vocab={f"cat-{i}": i + 1 for i in range(4)},
        tag_vocab={f"tag-{i}": i + 1 for i in range(4)},
        post_vocab={f"post-{i}": i + 1 for i in range(8)},
    )


def make_sample(label: float = 0.5) -> Sample:
    """Обучающая пара с реалистичными размерностями."""
    encoder = make_encoder()
    return Sample(
        user_dense=[0.5] * encoder.user_dim,
        user_history=[1, 2, 3],
        item_dense=[0.4] * encoder.item_dim,
        item_category=1,
        item_tags=[1, 2],
        label=label,
    )


def test_padding_fixes_length() -> None:
    assert _pad([1, 2], 5) == [1, 2, 0, 0, 0]
    assert _pad([1, 2, 3, 4, 5, 6], 3) == [1, 2, 3]
    assert _pad([], 4) == [0, 0, 0, 0]


def test_collate_builds_expected_tensors() -> None:
    batch = [make_sample(0.3), make_sample(0.9)]

    user_dense, _history, item_dense, category, tags, labels = collate(batch)

    encoder = FeatureEncoder()
    assert user_dense.shape == (2, encoder.user_dim)
    assert item_dense.shape == (2, encoder.item_dim)
    assert tags.shape == (2, MAX_TAGS_PER_ITEM)
    assert category.dtype == torch.long
    assert labels.tolist() == pytest.approx([0.3, 0.9])


def test_training_refuses_tiny_dataset(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Недостаточно данных"):
        train_model([make_sample()] * 10, make_encoder(), tmp_path)


def test_training_produces_checkpoints_and_metrics(tmp_path: Path) -> None:
    samples = [make_sample(0.2 + (index % 5) / 10) for index in range(MIN_SAMPLES_TO_TRAIN + 20)]

    report = train_model(
        samples,
        make_encoder(),
        tmp_path,
        embedding_dim=16,
        epochs=2,
        batch_size=32,
    )

    assert Path(report.user_tower_path).exists()
    assert Path(report.item_tower_path).exists()
    assert report.samples == len(samples)
    assert report.epochs == 2
    assert report.train_loss > 0
    assert 0.0 <= report.recall_at_10 <= 1.0
    assert 0.0 <= report.ndcg_at_10 <= 1.0


def test_evaluate_on_empty_holdout_is_zero() -> None:
    config = TowerConfig(user_dim=59, item_dim=15, embedding_dim=8, hidden_dim=16)

    assert evaluate(TwoTowerModel(config), []) == (0.0, 0.0, 0.0)


def test_onnx_export_matches_torch_output(tmp_path: Path) -> None:
    """Сервинг считает вектор в ONNX — он обязан совпадать с обучением."""
    encoder = FeatureEncoder()
    config = TowerConfig(user_dim=encoder.user_dim, item_dim=encoder.item_dim,
                         embedding_dim=16, hidden_dim=32)
    model = TwoTowerModel(config)
    model.eval()

    destination = export_user_tower_onnx(model, tmp_path / "user_tower.onnx")
    assert destination.exists()

    dense = torch.rand(1, encoder.user_dim)
    history = torch.zeros(1, MAX_HISTORY, dtype=torch.long)
    with torch.no_grad():
        expected = model.user_tower(dense, history).numpy()

    session = ort.InferenceSession(str(destination), providers=["CPUExecutionProvider"])
    actual = session.run(None, {"dense": dense.numpy(), "history": history.numpy()})[0]

    assert np.allclose(expected, actual, atol=1e-4)


async def test_vocabularies_reserve_zero_for_unknown(
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    tag = Tag(slug="stl", name_ru="STL", name_en="STL")
    session.add(tag)
    await session.commit()
    await make_post(session, author, slug="p", title_ru="Материал", category=category, tags=[tag])

    encoder = await TrainingDataBuilder(session).build_vocabularies()

    assert min(encoder.category_vocab.values()) >= 1
    assert min(encoder.tag_vocab.values()) >= 1
    assert min(encoder.post_vocab.values()) >= 1


async def test_collect_skips_zero_engagement(session: AsyncSession, author: User) -> None:
    engaged = await make_post(session, author, slug="engaged", title_ru="Вовлекающий")
    ignored = await make_post(session, author, slug="ignored", title_ru="Проигнорированный")
    session.add(
        UserProfileFeature(
            user_id=author.id,
            top_device=DeviceType.DESKTOP,
            reading_locale=Locale.RU,
        ),
    )
    session.add_all(
        [
            UserPostInteraction(user_id=author.id, post_id=engaged.id, engagement_score=0.8),
            UserPostInteraction(user_id=author.id, post_id=ignored.id, engagement_score=0.0),
        ],
    )
    await session.commit()

    builder = TrainingDataBuilder(session)
    samples = await builder.collect(await builder.build_vocabularies())

    assert len(samples) == 1
    assert samples[0].label == pytest.approx(0.8)


async def test_collect_ignores_unpublished_posts(session: AsyncSession, author: User) -> None:
    draft = await make_post(
        session,
        author,
        slug="draft",
        title_ru="Черновик",
        status=PostStatus.DRAFT,
    )
    session.add(
        UserProfileFeature(
            user_id=author.id,
            top_device=DeviceType.DESKTOP,
            reading_locale=Locale.RU,
        ),
    )
    session.add(UserPostInteraction(user_id=author.id, post_id=draft.id, engagement_score=0.9))
    await session.commit()

    builder = TrainingDataBuilder(session)

    assert await builder.collect(await builder.build_vocabularies()) == []


async def test_item_embeddings_are_normalised(session: AsyncSession, author: User) -> None:
    posts = [
        await make_post(session, author, slug=f"emb-{index}", title_ru=f"Материал {index}")
        for index in range(3)
    ]
    encoder = FeatureEncoder()
    config = TowerConfig(user_dim=encoder.user_dim, item_dim=encoder.item_dim,
                         embedding_dim=16, hidden_dim=32)

    embeddings = compute_item_embeddings(TwoTowerModel(config), encoder, posts)

    assert len(embeddings) == 3
    for vector in embeddings.values():
        assert len(vector) == 16
        assert sum(value * value for value in vector) == pytest.approx(1.0, abs=1e-4)


def test_item_embeddings_on_empty_input() -> None:
    encoder = FeatureEncoder()
    config = TowerConfig(user_dim=encoder.user_dim, item_dim=encoder.item_dim)

    assert compute_item_embeddings(TwoTowerModel(config), encoder, []) == {}


def test_tower_config_round_trips_through_dict() -> None:
    config = TowerConfig(user_dim=59, item_dim=15, embedding_dim=128)

    restored = TowerConfig(**config.to_dict())

    assert restored == config
