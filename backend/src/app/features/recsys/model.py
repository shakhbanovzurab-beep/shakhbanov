"""Двухбашенная нейросеть: раздельные энкодеры читателя и материала.

Башни обучаются совместно на in-batch softmax, а в проде работают порознь:
эмбеддинги материалов считаются офлайн и лежат в Qdrant, вектор читателя
считается на лету и идёт в ANN-поиск.
"""

from dataclasses import asdict, dataclass
from typing import Any

import torch
from torch import Tensor, nn


@dataclass(frozen=True, slots=True)
class TowerConfig:
    """Гиперпараметры модели; сохраняются рядом с весами."""

    user_dim: int
    item_dim: int
    embedding_dim: int = 256
    hidden_dim: int = 512
    num_categories: int = 64
    num_tags: int = 512
    num_items: int = 4096
    category_embedding_dim: int = 32
    tag_embedding_dim: int = 32
    history_embedding_dim: int = 64
    dropout: float = 0.2

    def to_dict(self) -> dict[str, Any]:
        """Сериализация для поля `feature_spec` версии модели."""
        return asdict(self)


class _MLP(nn.Module):
    """Двухслойный энкодер с нормализацией — общая часть обеих башен."""

    def __init__(self, in_dim: int, hidden_dim: int, out_dim: int, dropout: float) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, out_dim),
        )

    def forward(self, x: Tensor) -> Tensor:
        """Прогоняет плотный вход через энкодер."""
        encoded: Tensor = self.net(x)
        return encoded


class UserTower(nn.Module):
    """Кодирует профиль читателя и его недавнюю историю чтения."""

    def __init__(self, config: TowerConfig) -> None:
        super().__init__()
        self.history = nn.EmbeddingBag(
            config.num_items,
            config.history_embedding_dim,
            mode="mean",
            padding_idx=0,
        )
        self.encoder = _MLP(
            config.user_dim + config.history_embedding_dim,
            config.hidden_dim,
            config.embedding_dim,
            config.dropout,
        )

    def forward(self, dense: Tensor, history: Tensor) -> Tensor:
        """Возвращает L2-нормированный вектор читателя."""
        history_vec = self.history(history)
        merged = torch.cat([dense, history_vec], dim=-1)
        return nn.functional.normalize(self.encoder(merged), p=2.0, dim=-1)


class ItemTower(nn.Module):
    """Кодирует материал: контентные признаки, раздел и теги."""

    def __init__(self, config: TowerConfig) -> None:
        super().__init__()
        self.category = nn.Embedding(config.num_categories, config.category_embedding_dim)
        self.tags = nn.EmbeddingBag(
            config.num_tags,
            config.tag_embedding_dim,
            mode="mean",
            padding_idx=0,
        )
        self.encoder = _MLP(
            config.item_dim + config.category_embedding_dim + config.tag_embedding_dim,
            config.hidden_dim,
            config.embedding_dim,
            config.dropout,
        )

    def forward(self, dense: Tensor, category: Tensor, tags: Tensor) -> Tensor:
        """Возвращает L2-нормированный вектор материала."""
        merged = torch.cat([dense, self.category(category), self.tags(tags)], dim=-1)
        return nn.functional.normalize(self.encoder(merged), p=2.0, dim=-1)


class TwoTowerModel(nn.Module):
    """Обе башни вместе — используется только на обучении."""

    def __init__(self, config: TowerConfig) -> None:
        super().__init__()
        self.config = config
        self.user_tower = UserTower(config)
        self.item_tower = ItemTower(config)
        # Обучаемая температура: масштаб логитов подбирается вместе с весами.
        self.log_temperature = nn.Parameter(torch.tensor(2.9957))

    def forward(
        self,
        user_dense: Tensor,
        user_history: Tensor,
        item_dense: Tensor,
        item_category: Tensor,
        item_tags: Tensor,
    ) -> tuple[Tensor, Tensor]:
        """Считает эмбеддинги обеих сторон батча."""
        return (
            self.user_tower(user_dense, user_history),
            self.item_tower(item_dense, item_category, item_tags),
        )

    def logits(self, user_emb: Tensor, item_emb: Tensor) -> Tensor:
        """Матрица схожести батча, масштабированная температурой."""
        return user_emb @ item_emb.transpose(0, 1) * self.log_temperature.exp()


def sampled_softmax_loss(
    logits: Tensor,
    labels: Tensor,
    *,
    label_smoothing: float = 0.0,
) -> Tensor:
    """In-batch softmax: положительная пара на диагонали, остальные — негативы.

    Веса примеров берутся из engagement_score, поэтому дочитанный и сохранённый
    материал влияет на градиент сильнее, чем случайное открытие.
    """
    targets = torch.arange(logits.size(0), device=logits.device)
    per_sample = nn.functional.cross_entropy(
        logits,
        targets,
        reduction="none",
        label_smoothing=label_smoothing,
    )
    weights = labels.clamp_min(1e-3)
    return (per_sample * weights).sum() / weights.sum()
