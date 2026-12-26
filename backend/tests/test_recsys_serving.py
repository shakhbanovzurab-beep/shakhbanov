"""Переранжирование выдачи: свежесть, популярность, MMR-разнообразие."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.features.posts.models import Post, PostStats
from app.features.recsys.schemas import RecReason
from app.features.recsys.serving import (
    Candidate,
    explain,
    freshness_score,
    history_affinity,
    popularity_score,
    rerank_with_mmr,
)
from app.features.taxonomy.models import Category

WEIGHTS = {
    "content_similarity": 0.35,
    "reading_history": 0.25,
    "freshness": 0.20,
    "popularity": 0.15,
    "diversity": 0.05,
}


def make_post(slug: str, category_slug: str | None = None, views: int = 0) -> Post:
    """Материал в памяти — обращений к БД здесь не нужно."""
    post = Post(id=uuid4(), slug=slug, published_at=datetime.now(UTC))
    post.stats = PostStats(views=views)
    if category_slug:
        post.category = Category(slug=category_slug, name_ru=category_slug, name_en=category_slug)
    return post


def make_candidate(
    slug: str,
    *,
    similarity: float = 0.5,
    affinity: float = 0.0,
    freshness: float = 0.5,
    popularity: float = 0.0,
    category: str | None = None,
) -> Candidate:
    """Кандидат с заданными компонентами оценки."""
    return Candidate(
        post=make_post(slug, category),
        similarity=similarity,
        history_affinity=affinity,
        freshness=freshness,
        popularity=popularity,
    )


def test_freshness_halves_at_half_life() -> None:
    published = datetime.now(UTC) - timedelta(days=30)

    assert freshness_score(published, half_life_days=30.0) == pytest.approx(0.5, abs=0.01)


def test_freshness_is_one_for_brand_new() -> None:
    assert freshness_score(datetime.now(UTC), half_life_days=30.0) == pytest.approx(1.0, abs=0.01)


def test_freshness_decays_monotonically() -> None:
    now = datetime.now(UTC)
    scores = [freshness_score(now - timedelta(days=d), 30.0) for d in (0, 10, 60, 365)]

    assert scores == sorted(scores, reverse=True)


def test_freshness_is_zero_for_unpublished() -> None:
    assert freshness_score(None, 30.0) == 0.0


def test_popularity_is_logarithmic_and_bounded() -> None:
    assert popularity_score(0) == 0.0
    assert 0.0 < popularity_score(100) < popularity_score(10_000) < 1.0
    assert popularity_score(10**9) == 1.0


def test_popularity_growth_slows_down() -> None:
    """Разница между 100 и 1000 должна быть больше, чем между 100k и 101k."""
    early = popularity_score(1_000) - popularity_score(100)
    late = popularity_score(101_000) - popularity_score(100_000)

    assert early > late


def test_history_affinity_reads_category_weights() -> None:
    post = make_post("p", "statistics")

    assert history_affinity(post, {"statistics": 0.8}) == pytest.approx(0.8)
    assert history_affinity(post, {"python": 0.8}) == 0.0
    assert history_affinity(make_post("p"), {"statistics": 0.8}) == 0.0


def test_base_score_is_weighted_sum() -> None:
    candidate = make_candidate("p", similarity=1.0, affinity=1.0, freshness=1.0, popularity=1.0)

    expected = sum(WEIGHTS[key] for key in WEIGHTS if key != "diversity")
    assert candidate.base_score(WEIGHTS) == pytest.approx(expected)


def test_rerank_orders_by_relevance_without_diversity() -> None:
    weights = {**WEIGHTS, "diversity": 0.0}
    candidates = [
        make_candidate("low", similarity=0.1),
        make_candidate("high", similarity=0.9),
        make_candidate("mid", similarity=0.5),
    ]

    ranked = rerank_with_mmr(candidates, weights, {}, limit=3)

    assert [c.post.slug for c, _ in ranked] == ["high", "mid", "low"]


def test_rerank_respects_limit() -> None:
    candidates = [make_candidate(f"p{i}", similarity=i / 10) for i in range(10)]

    assert len(rerank_with_mmr(candidates, WEIGHTS, {}, limit=4)) == 4


def test_rerank_handles_fewer_candidates_than_slots() -> None:
    ranked = rerank_with_mmr([make_candidate("only")], WEIGHTS, {}, limit=5)

    assert len(ranked) == 1


def test_rerank_on_empty_pool_returns_nothing() -> None:
    assert rerank_with_mmr([], WEIGHTS, {}, limit=5) == []


def test_diversity_breaks_category_monoculture() -> None:
    """С высоким весом разнообразия выдача не должна быть из одного раздела."""
    candidates = [
        make_candidate("stat-1", similarity=0.95, category="statistics"),
        make_candidate("stat-2", similarity=0.94, category="statistics"),
        make_candidate("stat-3", similarity=0.93, category="statistics"),
        make_candidate("python-1", similarity=0.70, category="python"),
    ]
    diverse = {**WEIGHTS, "diversity": 0.9}

    slugs = [c.post.slug for c, _ in rerank_with_mmr(candidates, diverse, {}, limit=3)]

    assert "python-1" in slugs


def test_zero_diversity_allows_monoculture() -> None:
    candidates = [
        make_candidate("stat-1", similarity=0.95, category="statistics"),
        make_candidate("stat-2", similarity=0.94, category="statistics"),
        make_candidate("python-1", similarity=0.70, category="python"),
    ]
    greedy = {**WEIGHTS, "diversity": 0.0}

    slugs = [c.post.slug for c, _ in rerank_with_mmr(candidates, greedy, {}, limit=2)]

    assert slugs == ["stat-1", "stat-2"]


def test_diversity_penalises_similar_embeddings() -> None:
    twin_a = make_candidate("twin-a", similarity=0.95)
    twin_b = make_candidate("twin-b", similarity=0.94)
    distinct = make_candidate("distinct", similarity=0.80)
    embeddings = {
        twin_a.post.id: [1.0, 0.0],
        twin_b.post.id: [1.0, 0.0],
        distinct.post.id: [0.0, 1.0],
    }
    diverse = {**WEIGHTS, "diversity": 0.8}

    ranked = rerank_with_mmr([twin_a, twin_b, distinct], diverse, embeddings, limit=2)

    assert [c.post.slug for c, _ in ranked] == ["twin-a", "distinct"]


def test_rerank_never_repeats_a_post() -> None:
    candidates = [make_candidate(f"p{i}", similarity=0.5) for i in range(6)]

    slugs = [c.post.slug for c, _ in rerank_with_mmr(candidates, WEIGHTS, {}, limit=6)]

    assert len(set(slugs)) == len(slugs)


def test_scores_are_non_negative() -> None:
    candidates = [make_candidate(f"p{i}", similarity=0.1) for i in range(4)]
    diverse = {**WEIGHTS, "diversity": 1.0}

    assert all(score >= 0.0 for _, score in rerank_with_mmr(candidates, diverse, {}, limit=4))


def test_explain_names_the_dominant_component() -> None:
    similar = make_candidate("s", similarity=1.0, affinity=0.0, freshness=0.0, popularity=0.0)
    fresh = make_candidate("f", similarity=0.0, affinity=0.0, freshness=1.0, popularity=0.0)

    assert explain(similar, WEIGHTS) == RecReason.SIMILAR_TO_READ
    assert explain(fresh, WEIGHTS) == RecReason.FRESH
