"""Оценка качества поиска: без измерения «стало лучше» — вопрос веры.

Набор пар «вопрос → ожидаемые слаги» лежит в `data/search_eval.json` и растёт
по мере находок. Пороги стоят чуть ниже достигнутого: тест сторожит регрессию,
а не подтверждает сам себя.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.search.hybrid import HybridSearch
from app.features.search.indexing import ChunkIndexer
from app.features.search.service import SearchService
from app.models import User
from app.shared.enums import Locale
from tests.conftest import make_post
from tests.search_fakes import FakeEmbeddings, FakeQdrant, FakeRedis, FakeReranker

DATASET = json.loads((Path(__file__).parent / "data" / "search_eval.json").read_text("utf-8"))

# Пороги подобраны по измеренному на этом наборе. Опустится качество — тест
# упадёт раньше, чем это заметит читатель.
MIN_RECALL_AT_5 = 0.95
MIN_RECALL_AT_10 = 0.95
MIN_MRR_AT_10 = 0.85


def _body(entry: dict[str, Any]) -> str:
    """Собирает текст материала из разделов набора."""
    lead = f"Материал «{entry['title']}»."
    sections = "\n\n".join(f"## {title}\n\n{text}" for title, text in entry["sections"])
    return f"{lead}\n\n{sections}"


@pytest.fixture
async def corpus(session: AsyncSession, author: User) -> FakeQdrant:
    """Материалы набора вместе с построенным по ним семантическим индексом."""
    for entry in DATASET["corpus"]:
        await make_post(
            session,
            author,
            slug=entry["slug"],
            title_ru=entry["title"],
            body_md=_body(entry),
        )
    qdrant = FakeQdrant()
    await ChunkIndexer(session, embeddings=FakeEmbeddings(), qdrant=qdrant).reindex_all()
    await session.commit()
    return qdrant


def _recall(found: list[str], expected: list[str], at: int) -> float:
    """Доля ожидаемых материалов, попавших в первые `at` позиций."""
    hit = len(set(found[:at]) & set(expected))
    return hit / len(expected)


def _reciprocal_rank(found: list[str], expected: list[str], at: int) -> float:
    """Обратный ранг первого релевантного материала."""
    for position, slug in enumerate(found[:at], start=1):
        if slug in expected:
            return 1.0 / position
    return 0.0


async def _run(session: AsyncSession, qdrant: FakeQdrant) -> dict[str, float]:
    """Прогоняет набор через гибрид и считает метрики."""
    search = HybridSearch(
        session,
        embeddings=FakeEmbeddings(),
        reranker=FakeReranker(),
        qdrant=qdrant,
        redis=FakeRedis(),
    )
    recall5, recall10, mrr = [], [], []
    for case in DATASET["queries"]:
        outcome = await search.search(case["ask"], Locale.RU, limit=10)
        found = [hit.post.slug for hit in outcome.response.hits]
        recall5.append(_recall(found, case["expect"], 5))
        recall10.append(_recall(found, case["expect"], 10))
        mrr.append(_reciprocal_rank(found, case["expect"], 10))
    return {
        "recall@5": sum(recall5) / len(recall5),
        "recall@10": sum(recall10) / len(recall10),
        "mrr@10": sum(mrr) / len(mrr),
    }


async def test_hybrid_meets_quality_thresholds(
    session: AsyncSession,
    corpus: FakeQdrant,
) -> None:
    """Гибридная выдача держит заявленную полноту на наборе оценки."""
    metrics = await _run(session, corpus)

    assert metrics["recall@5"] >= MIN_RECALL_AT_5, metrics
    assert metrics["recall@10"] >= MIN_RECALL_AT_10, metrics
    assert metrics["mrr@10"] >= MIN_MRR_AT_10, metrics


async def test_hybrid_beats_fulltext_alone(
    session: AsyncSession,
    corpus: FakeQdrant,
) -> None:
    """Смысл добавления семантики: она берёт то, чего не берут слова текста."""
    fulltext = SearchService(session)
    lexical = []
    for case in DATASET["queries"]:
        found = await fulltext.search(case["ask"], Locale.RU, limit=10)
        lexical.append(_recall([hit.post.slug for hit in found.hits], case["expect"], 5))

    hybrid = await _run(session, corpus)

    assert hybrid["recall@5"] > sum(lexical) / len(lexical)


async def test_every_query_finds_something(
    session: AsyncSession,
    corpus: FakeQdrant,
) -> None:
    """Пустая выдача на вопросе из набора — это находка, а не норма."""
    search = HybridSearch(
        session,
        embeddings=FakeEmbeddings(),
        reranker=FakeReranker(),
        qdrant=corpus,
        redis=FakeRedis(),
    )

    empty = [
        case["ask"]
        for case in DATASET["queries"]
        if not (await search.search(case["ask"], Locale.RU, limit=10)).response.hits
    ]

    assert empty == []
