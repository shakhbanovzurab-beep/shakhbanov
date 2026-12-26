"""Кодирование признаков читателя и материала."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.events.models import UserPostInteraction, UserProfileFeature
from app.features.events.service import EventService
from app.features.recsys.features import (
    COUNTRY_VOCAB,
    REACTION_VOCAB,
    FeatureEncoder,
    interaction_label,
)
from app.models import Category, Tag, User
from app.shared.enums import DeviceType, Locale
from tests.conftest import make_post


@pytest.fixture
def encoder() -> FeatureEncoder:
    """Кодировщик с небольшими словарями."""
    return FeatureEncoder(
        category_vocab={"statistics": 1, "python": 2},
        tag_vocab={"stl": 1, "pandas": 2},
        post_vocab={},
    )


def make_profile(**overrides: object) -> UserProfileFeature:
    """Профиль с разумными значениями по умолчанию."""
    defaults: dict[str, object] = {
        "total_views": 100,
        "total_completions": 40,
        "avg_completion_rate": 0.4,
        "avg_dwell_seconds": 300.0,
        "avg_reading_time_pref": 12.0,
        "difficulty_pref": 3.5,
        "favorites_count": 10,
        "notes_count": 25,
        "comments_count": 4,
        "reactions_count": 8,
        "leo_questions_count": 3,
        "top_country": "RU",
        "top_device": DeviceType.DESKTOP,
        "reading_locale": Locale.RU,
        "reaction_histogram": {"🔥": 5, "🤯": 3},
        "active_hours": [0.0] * 24,
        "recent_post_ids": [],
    }
    return UserProfileFeature(**{**defaults, **overrides})  # type: ignore[arg-type]


def test_user_vector_has_declared_dimension(encoder: FeatureEncoder) -> None:
    assert len(encoder.encode_user(make_profile()).values) == encoder.user_dim


def test_cold_user_gets_zero_vector(encoder: FeatureEncoder) -> None:
    features = encoder.encode_user(None)

    assert len(features.values) == encoder.user_dim
    assert all(value == 0.0 for value in features.values)
    assert features.history_item_ids == []


def test_all_user_features_are_bounded(encoder: FeatureEncoder) -> None:
    """Экстремальные значения не должны выбивать признаки из [0, 1]."""
    extreme = make_profile(
        total_views=10**9,
        total_completions=10**9,
        avg_dwell_seconds=10**6,
        avg_reading_time_pref=10**4,
        favorites_count=10**6,
        notes_count=10**6,
        comments_count=10**6,
    )

    values = encoder.encode_user(extreme).values

    assert all(0.0 <= value <= 1.0 for value in values)


def test_reaction_histogram_becomes_shares(encoder: FeatureEncoder) -> None:
    profile = make_profile(reaction_histogram={"🔥": 3, "❤️": 1})

    values = encoder.encode_user(profile).values
    offset = 11
    shares = values[offset : offset + len(REACTION_VOCAB)]

    assert shares[REACTION_VOCAB.index("🔥")] == pytest.approx(0.75)
    assert shares[REACTION_VOCAB.index("❤️")] == pytest.approx(0.25)
    assert sum(shares) == pytest.approx(1.0)


def test_unknown_country_falls_into_other_bucket(encoder: FeatureEncoder) -> None:
    known = encoder.encode_user(make_profile(top_country="RU")).values
    unknown = encoder.encode_user(make_profile(top_country="ZW")).values

    assert known != unknown
    assert sum(known) > 0
    assert sum(unknown) > 0


def test_country_vocabulary_has_no_duplicates() -> None:
    assert len(set(COUNTRY_VOCAB)) == len(COUNTRY_VOCAB)


def test_active_hours_normalised_to_shares(encoder: FeatureEncoder) -> None:
    hours = [0.0] * 24
    hours[9] = 3.0
    hours[21] = 1.0

    values = encoder.encode_user(make_profile(active_hours=hours)).values
    hour_shares = values[-24:]

    assert hour_shares[9] == pytest.approx(0.75)
    assert hour_shares[21] == pytest.approx(0.25)


def test_history_is_capped_and_mapped(encoder: FeatureEncoder) -> None:
    encoder.post_vocab = {str(index): index + 1 for index in range(100)}
    profile = make_profile(recent_post_ids=[str(index) for index in range(100)])

    history = encoder.encode_user(profile).history_item_ids

    assert len(history) == 50
    assert history[0] == 1


async def test_item_vector_has_declared_dimension(
    session: AsyncSession,
    author: User,
    encoder: FeatureEncoder,
) -> None:
    post = await make_post(session, author, slug="item", title_ru="Материал")

    features = encoder.encode_item(post)

    assert len(features.values) == encoder.item_dim
    assert all(0.0 <= value <= 1.0 for value in features.values)


async def test_item_maps_category_and_tags(
    session: AsyncSession,
    author: User,
    category: Category,
    encoder: FeatureEncoder,
) -> None:
    tag = Tag(slug="stl", name_ru="STL", name_en="STL")
    session.add(tag)
    await session.commit()
    post = await make_post(
        session,
        author,
        slug="tagged",
        title_ru="С тегом",
        category=category,
        tags=[tag],
    )

    features = encoder.encode_item(post)

    assert features.category_id == 1
    assert features.tag_ids == [1]


async def test_unknown_category_maps_to_zero(
    session: AsyncSession,
    author: User,
    encoder: FeatureEncoder,
) -> None:
    post = await make_post(session, author, slug="no-cat", title_ru="Без раздела")

    assert encoder.encode_item(post).category_id == 0


async def test_older_post_has_higher_age_feature(
    session: AsyncSession,
    author: User,
    encoder: FeatureEncoder,
) -> None:
    fresh = await make_post(session, author, slug="new", title_ru="Свежий")
    old = await make_post(
        session,
        author,
        slug="ancient",
        title_ru="Древний",
        published_at=datetime.now(UTC) - timedelta(days=900),
    )

    age_index = 6
    assert encoder.encode_item(old).values[age_index] > encoder.encode_item(fresh).values[age_index]


def make_interaction(**overrides: object) -> UserPostInteraction:
    """Свёртка взаимодействия с нулями по умолчанию."""
    defaults: dict[str, object] = {
        "impressions": 0,
        "clicks": 0,
        "views": 0,
        "max_scroll_depth": 0.0,
        "total_dwell_seconds": 0,
        "completed": False,
        "is_favorite": False,
        "notes_count": 0,
        "comments_count": 0,
        "reaction_emoji": None,
        "shared": False,
        "asked_leo": False,
        "discussion_partners": 0,
        "engagement_score": 0.0,
    }
    return UserPostInteraction(**{**defaults, **overrides})  # type: ignore[arg-type]


def test_engagement_score_is_zero_without_signals() -> None:
    assert EventService.engagement_score(make_interaction()) == 0.0


def test_engagement_score_grows_with_signals() -> None:
    opened = EventService.engagement_score(make_interaction(views=1))
    read = EventService.engagement_score(
        make_interaction(views=1, max_scroll_depth=1.0, completed=True),
    )
    engaged = EventService.engagement_score(
        make_interaction(
            views=1,
            max_scroll_depth=1.0,
            completed=True,
            is_favorite=True,
            notes_count=3,
            comments_count=2,
            reaction_emoji="🔥",
            shared=True,
        ),
    )

    assert 0.0 < opened < read < engaged


def test_engagement_score_never_exceeds_one() -> None:
    maxed = make_interaction(
        views=99,
        max_scroll_depth=1.0,
        completed=True,
        is_favorite=True,
        notes_count=99,
        comments_count=99,
        reaction_emoji="❤️",
        shared=True,
    )

    assert EventService.engagement_score(maxed) == 1.0


def test_interaction_label_reads_engagement_score() -> None:
    assert interaction_label(make_interaction(engagement_score=0.42)) == pytest.approx(0.42)
