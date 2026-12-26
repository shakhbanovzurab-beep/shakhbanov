"""Двухбашенная модель: формы тензоров, нормировка и функция потерь."""

import pytest
import torch

from app.features.recsys.features import FeatureEncoder
from app.features.recsys.model import TowerConfig, TwoTowerModel, sampled_softmax_loss

BATCH = 8
EMB = 32


@pytest.fixture
def config() -> TowerConfig:
    """Небольшая конфигурация, чтобы тесты шли быстро."""
    encoder = FeatureEncoder()
    return TowerConfig(
        user_dim=encoder.user_dim,
        item_dim=encoder.item_dim,
        embedding_dim=EMB,
        hidden_dim=64,
        num_items=128,
        num_categories=16,
        num_tags=32,
    )


@pytest.fixture
def batch(config: TowerConfig) -> tuple[torch.Tensor, ...]:
    """Синтетический батч фиксированной формы."""
    return (
        torch.rand(BATCH, config.user_dim),
        torch.randint(0, config.num_items, (BATCH, 10)),
        torch.rand(BATCH, config.item_dim),
        torch.randint(0, config.num_categories, (BATCH,)),
        torch.randint(0, config.num_tags, (BATCH, 5)),
    )


def test_towers_produce_expected_shapes(
    config: TowerConfig,
    batch: tuple[torch.Tensor, ...],
) -> None:
    model = TwoTowerModel(config)

    user_emb, item_emb = model(*batch)

    assert user_emb.shape == (BATCH, EMB)
    assert item_emb.shape == (BATCH, EMB)


def test_embeddings_are_l2_normalised(
    config: TowerConfig,
    batch: tuple[torch.Tensor, ...],
) -> None:
    model = TwoTowerModel(config)

    user_emb, item_emb = model(*batch)

    assert torch.allclose(user_emb.norm(dim=-1), torch.ones(BATCH), atol=1e-5)
    assert torch.allclose(item_emb.norm(dim=-1), torch.ones(BATCH), atol=1e-5)


def test_logits_form_square_similarity_matrix(
    config: TowerConfig,
    batch: tuple[torch.Tensor, ...],
) -> None:
    model = TwoTowerModel(config)
    user_emb, item_emb = model(*batch)

    logits = model.logits(user_emb, item_emb)

    assert logits.shape == (BATCH, BATCH)


def test_towers_can_run_independently(
    config: TowerConfig,
    batch: tuple[torch.Tensor, ...],
) -> None:
    """В проде башни работают порознь: item — офлайн, user — на запрос."""
    model = TwoTowerModel(config)
    model.eval()  # как при сервинге: dropout выключен, результат детерминирован
    user_dense, history, item_dense, category, tags = batch

    alone = model.user_tower(user_dense, history)
    together, _ = model(*batch)

    assert torch.allclose(alone, together, atol=1e-6)
    assert model.item_tower(item_dense, category, tags).shape == (BATCH, EMB)


def test_loss_is_finite_and_positive() -> None:
    logits = torch.randn(BATCH, BATCH)
    labels = torch.rand(BATCH)

    loss = sampled_softmax_loss(logits, labels)

    assert torch.isfinite(loss)
    assert loss.item() > 0


def test_loss_rewards_correct_diagonal() -> None:
    labels = torch.ones(BATCH)
    perfect = torch.eye(BATCH) * 10.0
    scrambled = torch.eye(BATCH).roll(1, dims=1) * 10.0

    assert sampled_softmax_loss(perfect, labels) < sampled_softmax_loss(scrambled, labels)


def test_loss_weights_by_engagement() -> None:
    """Пара с высоким engagement должна влиять на потери сильнее."""
    logits = torch.eye(2) * 0.0
    logits[0, 1] = 5.0  # первая пара предсказана плохо

    weak = sampled_softmax_loss(logits, torch.tensor([0.01, 1.0]))
    strong = sampled_softmax_loss(logits, torch.tensor([1.0, 1.0]))

    assert strong > weak


def test_gradients_reach_both_towers(
    config: TowerConfig,
    batch: tuple[torch.Tensor, ...],
) -> None:
    model = TwoTowerModel(config)
    user_emb, item_emb = model(*batch)

    sampled_softmax_loss(model.logits(user_emb, item_emb), torch.rand(BATCH)).backward()

    user_grad = model.user_tower.encoder.net[0].weight.grad
    item_grad = model.item_tower.encoder.net[0].weight.grad
    assert user_grad is not None
    assert item_grad is not None
    assert user_grad.abs().sum() > 0
    assert item_grad.abs().sum() > 0


def test_model_overfits_a_tiny_batch(
    config: TowerConfig,
    batch: tuple[torch.Tensor, ...],
) -> None:
    """Санити-проверка обучаемости: на крошечном батче потери должны падать."""
    torch.manual_seed(0)
    model = TwoTowerModel(config)
    optimiser = torch.optim.Adam(model.parameters(), lr=1e-2)
    labels = torch.ones(BATCH)

    losses = []
    for _ in range(40):
        optimiser.zero_grad()
        user_emb, item_emb = model(*batch)
        loss = sampled_softmax_loss(model.logits(user_emb, item_emb), labels)
        loss.backward()
        optimiser.step()
        losses.append(loss.item())

    assert losses[-1] < losses[0]
