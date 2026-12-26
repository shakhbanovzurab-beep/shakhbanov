"""Инженерия признаков для двухбашенной модели.

Item-башня получает контентные признаки материала, user-башня — агрегаты
поведения читателя: дочитываемость, избранное, заметки, комментарии и
обсуждения, реакции, страна, устройство, язык и время активности.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from math import log1p
from typing import Final

from app.features.events.models import UserPostInteraction, UserProfileFeature
from app.features.posts.models import Post
from app.shared.enums import DeviceType, Locale

# Порядок реакций фиксирован: индекс = позиция в векторе признаков.
REACTION_VOCAB: Final[tuple[str, ...]] = ("🔥", "🤯", "👏", "🤔", "❤️")
DEVICE_VOCAB: Final[tuple[DeviceType, ...]] = (
    DeviceType.DESKTOP,
    DeviceType.MOBILE,
    DeviceType.TABLET,
)
LOCALE_VOCAB: Final[tuple[Locale, ...]] = (Locale.RU, Locale.EN)

# Страны с заметной долей аудитории; остальное сворачивается в «прочее».
COUNTRY_VOCAB: Final[tuple[str, ...]] = (
    "RU", "KZ", "BY", "UA", "DE", "US", "IL", "GE", "AM", "AE", "RS", "TR",
)

MAX_DIFFICULTY: Final = 5
MAX_READING_TIME: Final = 40.0
MAX_HISTORY: Final = 50


def _one_hot(value: object, vocab: tuple[object, ...], *, with_other: bool = True) -> list[float]:
    """Однократное кодирование с опциональной корзиной «прочее»."""
    vector = [0.0] * (len(vocab) + (1 if with_other else 0))
    try:
        vector[vocab.index(value)] = 1.0
    except ValueError:
        if with_other:
            vector[-1] = 1.0
    return vector


def _normalize(value: float, ceiling: float) -> float:
    """Сжимает величину в [0, 1] относительно потолка."""
    if ceiling <= 0:
        return 0.0
    return max(0.0, min(1.0, value / ceiling))


@dataclass(frozen=True, slots=True)
class ItemFeatures:
    """Числовые признаки материала."""

    values: list[float]
    category_id: int
    tag_ids: list[int] = field(default_factory=list)

    @property
    def dim(self) -> int:
        """Размерность плотной части."""
        return len(self.values)


@dataclass(frozen=True, slots=True)
class UserFeatures:
    """Числовые признаки читателя и его недавняя история."""

    values: list[float]
    history_item_ids: list[int]

    @property
    def dim(self) -> int:
        """Размерность плотной части."""
        return len(self.values)


class FeatureEncoder:
    """Переводит ORM-объекты в векторы фиксированной длины.

    Словари категорий и тегов приходят снаружи: их строит обучающий пайплайн
    и сохраняет вместе с версией модели, чтобы сервинг кодировал так же.
    """

    def __init__(
        self,
        category_vocab: dict[str, int] | None = None,
        tag_vocab: dict[str, int] | None = None,
        post_vocab: dict[str, int] | None = None,
    ) -> None:
        self.category_vocab = category_vocab or {}
        self.tag_vocab = tag_vocab or {}
        self.post_vocab = post_vocab or {}

    # --- Item ---

    def encode_item(self, post: Post, *, now: datetime | None = None) -> ItemFeatures:
        """Кодирует материал: длина, плотность кода и формул, свежесть, отклик."""
        moment = now or datetime.now(UTC)
        age_days = (
            (moment - post.published_at).total_seconds() / 86_400.0
            if post.published_at is not None
            else 0.0
        )
        stats = post.stats
        values = [
            _normalize(post.reading_time_minutes, MAX_READING_TIME),
            _normalize(post.difficulty, MAX_DIFFICULTY),
            _normalize(log1p(post.word_count), log1p(20_000)),
            _normalize(post.code_block_count, 15.0),
            _normalize(post.math_block_count, 15.0),
            _normalize(post.image_count, 15.0),
            _normalize(log1p(age_days), log1p(1_500)),
            _normalize(log1p(stats.views if stats else 0), log1p(200_000)),
            stats.completion_rate if stats else 0.0,
            stats.avg_scroll_depth if stats else 0.0,
            _normalize(log1p(stats.favorites if stats else 0), log1p(5_000)),
            _normalize(log1p(stats.comments if stats else 0), log1p(1_000)),
            _normalize(log1p(stats.reactions if stats else 0), log1p(5_000)),
            _normalize(log1p(stats.notes if stats else 0), log1p(2_000)),
            1.0 if post.series_id is not None else 0.0,
        ]
        category_key = post.category.slug if post.category else ""
        return ItemFeatures(
            values=values,
            category_id=self.category_vocab.get(category_key, 0),
            tag_ids=[self.tag_vocab[t.slug] for t in post.tags if t.slug in self.tag_vocab],
        )

    @property
    def item_dim(self) -> int:
        """Размерность плотной части item-башни."""
        return 15

    # --- User ---

    def encode_user(self, profile: UserProfileFeature | None) -> UserFeatures:
        """Кодирует профиль читателя; для нового пользователя — нулевой вектор."""
        if profile is None:
            return UserFeatures(values=[0.0] * self.user_dim, history_item_ids=[])

        reactions = profile.reaction_histogram or {}
        total_reactions = sum(reactions.values()) or 1
        reaction_shares = [reactions.get(emoji, 0) / total_reactions for emoji in REACTION_VOCAB]

        hours = profile.active_hours or [0.0] * 24
        hours_total = sum(hours) or 1.0
        hour_shares = [h / hours_total for h in hours[:24]]
        hour_shares += [0.0] * (24 - len(hour_shares))

        values: list[float] = [
            _normalize(log1p(profile.total_views), log1p(5_000)),
            _normalize(log1p(profile.total_completions), log1p(2_000)),
            profile.avg_completion_rate,
            _normalize(profile.avg_dwell_seconds, 1_800.0),
            _normalize(profile.avg_reading_time_pref, MAX_READING_TIME),
            _normalize(profile.difficulty_pref, MAX_DIFFICULTY),
            _normalize(log1p(profile.favorites_count), log1p(500)),
            _normalize(log1p(profile.notes_count), log1p(1_000)),
            _normalize(log1p(profile.comments_count), log1p(500)),
            _normalize(log1p(profile.reactions_count), log1p(500)),
            _normalize(log1p(profile.leo_questions_count), log1p(500)),
        ]
        values += reaction_shares
        values += _one_hot(profile.top_device, DEVICE_VOCAB)
        values += _one_hot(profile.reading_locale, LOCALE_VOCAB, with_other=False)
        values += _one_hot(profile.top_country, COUNTRY_VOCAB)
        values += hour_shares

        history = [
            self.post_vocab[str(pid)]
            for pid in (profile.recent_post_ids or [])
            if str(pid) in self.post_vocab
        ]
        return UserFeatures(values=values, history_item_ids=history[:MAX_HISTORY])

    @property
    def user_dim(self) -> int:
        """Размерность плотной части user-башни."""
        return (
            11
            + len(REACTION_VOCAB)
            + len(DEVICE_VOCAB)
            + 1
            + len(LOCALE_VOCAB)
            + len(COUNTRY_VOCAB)
            + 1
            + 24
        )


def interaction_label(interaction: UserPostInteraction) -> float:
    """Целевая переменная пары «пользователь × материал»."""
    return interaction.engagement_score
