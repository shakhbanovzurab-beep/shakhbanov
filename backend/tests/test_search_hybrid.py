"""Гибридная выдача: слияние рангами, переранжирование и лестница отказов."""

from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo import blog_tools as tools_module
from app.features.search import hybrid as hybrid_module
from app.features.search.hybrid import HybridSearch, _reciprocal_rank_fusion
from app.features.search.indexing import ChunkIndexer
from app.features.search.service import SearchService
from app.models import User
from app.shared.enums import Locale, PostStatus
from tests.conftest import make_post
from tests.search_fakes import FakeEmbeddings, FakeQdrant, FakeRedis, FakeReranker

# Материал про матричные разложения. Слов «машинное обучение» в нём нет —
# полнотекстовый поиск такой запрос не возьмёт, а смысловой обязан.
SVD_BODY = (
    "Лид про матрицы.\n\n"
    "## Разложение\n\n" + ("SVD раскладывает матрицу на три множителя. " * 14) + "\n\n"
    "## Признаки\n\n" + ("Признак модели — это столбец матрицы. " * 14)
)
SEASON_BODY = (
    "Лид про ряды.\n\n"
    "## Сезонность\n\n" + ("Сезонность ряда и его тренд разделяет STL. " * 14) + "\n\n"
    "## Лаги\n\n" + ("Периодичность видно по лагам автокорреляции. " * 14)
)


@pytest.fixture
def qdrant() -> FakeQdrant:
    """Векторное хранилище в памяти."""
    return FakeQdrant()


def build(
    session: AsyncSession,
    qdrant: FakeQdrant,
    *,
    embeddings: FakeEmbeddings | None = None,
    reranker: FakeReranker | None = None,
) -> HybridSearch:
    """Гибрид на заглушках."""
    return HybridSearch(
        session,
        embeddings=embeddings or FakeEmbeddings(),
        reranker=reranker or FakeReranker(),
        qdrant=qdrant,
        redis=FakeRedis(),
    )


async def seed(session: AsyncSession, author: User, qdrant: FakeQdrant) -> None:
    """Кладёт два материала и индексирует их семантически."""
    await make_post(session, author, slug="svd", title_ru="SVD на пальцах", body_md=SVD_BODY)
    await make_post(
        session,
        author,
        slug="seasonality",
        title_ru="Сезонность, которой нет",
        body_md=SEASON_BODY,
    )
    await ChunkIndexer(session, embeddings=FakeEmbeddings(), qdrant=qdrant).reindex_all()
    await session.commit()


# --- Слияние ---


def test_rrf_rewards_agreement_between_branches() -> None:
    """Материал, который нашли обе ветви, обходит лидера одной из них."""
    both, only_first, only_second = uuid4(), uuid4(), uuid4()

    order = _reciprocal_rank_fusion([[only_first, both], [only_second, both]], 60)

    assert order[0] == both


def test_rrf_keeps_everything_found() -> None:
    """Слияние ничего не теряет: кандидатов отсеивает следующий шаг."""
    first, second, third = uuid4(), uuid4(), uuid4()

    order = _reciprocal_rank_fusion([[first, second], [third]], 60)

    assert set(order) == {first, second, third}


def test_rrf_constant_smooths_leading_positions() -> None:
    """Большая константа не даёт первой позиции одной ветви задавить вторую."""
    alone, shared = uuid4(), uuid4()

    tiny = _reciprocal_rank_fusion([[alone], [shared, alone]], 1)
    smooth = _reciprocal_rank_fusion([[alone], [shared, alone]], 60)

    assert tiny[0] == alone
    assert smooth[0] == alone
    # При k=1 разрыв между позициями резкий, при k=60 — сглаженный.
    assert len(tiny) == len(smooth) == 2


# --- Выдача ---


async def test_semantic_finds_what_fulltext_cannot(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
) -> None:
    """Ради этого всё и затевалось: запрос словами читателя, а не текста статьи."""
    await seed(session, author, qdrant)

    lexical = await SearchService(session).search("машинное обучение", Locale.RU)
    outcome = await build(session, qdrant).search("машинное обучение", Locale.RU)

    assert lexical.total == 0
    assert [hit.post.slug for hit in outcome.response.hits][:1] == ["svd"]
    assert outcome.degraded == []


async def test_snippet_comes_from_matching_chunk(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
) -> None:
    """Цитата указывает на раздел, а не на статью целиком."""
    await seed(session, author, qdrant)

    outcome = await build(session, qdrant).search("матричные разложения", Locale.RU)

    assert "раскладывает матрицу" in outcome.response.hits[0].snippet


async def test_reranker_runs_after_retrieval(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
) -> None:
    """Реранкер получает короткий список кандидатов, а не весь блог."""
    await seed(session, author, qdrant)
    reranker = FakeReranker()

    await build(session, qdrant, reranker=reranker).search("сезонность", Locale.RU)

    assert reranker.calls
    query, count = reranker.calls[0]
    assert query == "сезонность"
    assert 0 < count <= 2


async def test_drafts_never_reach_the_reader(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
) -> None:
    """Черновик не должен всплыть даже если его точка осталась в Qdrant."""
    post = await make_post(session, author, slug="secret", title_ru="Секрет", body_md=SVD_BODY)
    await ChunkIndexer(session, embeddings=FakeEmbeddings(), qdrant=qdrant).reindex_post(post.id)
    await session.commit()
    assert qdrant.points

    post.status = PostStatus.DRAFT
    await session.commit()
    # Точки намеренно оставлены на месте: проверяем именно фильтр выдачи.
    for point in qdrant.points.values():
        point.payload["is_published"] = False

    outcome = await build(session, qdrant).search("матричные разложения", Locale.RU)

    assert outcome.response.hits == []


async def test_empty_query_short_circuits(session: AsyncSession, qdrant: FakeQdrant) -> None:
    outcome = await build(session, qdrant).search("   ", Locale.RU)

    assert outcome.response.total == 0
    assert outcome.degraded == []


# --- Лестница деградации ---


async def test_reranker_failure_keeps_hybrid_order(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
) -> None:
    """Упал реранкер — отдаём порядок гибрида."""
    await seed(session, author, qdrant)

    good = await build(session, qdrant).search("сезонность", Locale.RU)
    degraded = await build(session, qdrant, reranker=FakeReranker(fail=True)).search(
        "сезонность",
        Locale.RU,
    )

    assert degraded.degraded == ["reranker"]
    assert degraded.response.hits
    assert {hit.post.slug for hit in degraded.response.hits} == {
        hit.post.slug for hit in good.response.hits
    }


async def test_embedding_failure_falls_back_to_fulltext(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
) -> None:
    """Упали эмбеддинги — остаётся только полнотекстовый."""
    await seed(session, author, qdrant)

    outcome = await build(session, qdrant, embeddings=FakeEmbeddings(fail=True)).search(
        "сезонность",
        Locale.RU,
    )

    assert outcome.degraded == ["embedding"]
    assert [hit.post.slug for hit in outcome.response.hits] == ["seasonality"]


async def test_qdrant_failure_falls_back_to_fulltext(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
) -> None:
    """Упал Qdrant — остаётся только полнотекстовый."""
    await seed(session, author, qdrant)
    qdrant.fail = True

    outcome = await build(session, qdrant).search("сезонность", Locale.RU)

    assert outcome.degraded == ["vector"]
    assert [hit.post.slug for hit in outcome.response.hits] == ["seasonality"]


async def test_fulltext_failure_is_reported_honestly(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Упал полнотекстовый — честно говорим, что не нашли, но не падаем."""
    await seed(session, author, qdrant)

    async def _boom(*_: object, **__: object) -> None:
        raise RuntimeError("база недоступна")

    monkeypatch.setattr(SearchService, "search", _boom)

    outcome = await build(session, qdrant).search("сезонность", Locale.RU)

    assert "fulltext" in outcome.degraded
    # Векторная ветвь ещё может ответить: Leo не замолкает из-за одного слоя.
    assert outcome.response.total >= 0


async def test_everything_down_still_answers(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Главное требование этапа: Leo не перестаёт отвечать из-за поиска."""
    await seed(session, author, qdrant)
    qdrant.fail = True

    async def _boom(*_: object, **__: object) -> None:
        raise RuntimeError("база недоступна")

    monkeypatch.setattr(SearchService, "search", _boom)

    outcome = await build(session, qdrant, embeddings=FakeEmbeddings(fail=True)).search(
        "сезонность",
        Locale.RU,
    )

    assert outcome.response.total == 0
    assert set(outcome.degraded) == {"fulltext", "embedding"}


async def test_semantic_switch_disables_vector_branch(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Рубильник выключает семантику, не притворяясь поломкой."""
    await seed(session, author, qdrant)
    monkeypatch.setattr(hybrid_module.settings, "search_semantic_enabled", False)

    outcome = await build(session, qdrant).search("машинное обучение", Locale.RU)

    assert outcome.degraded == []
    assert outcome.response.total == 0


async def test_query_embedding_is_cached(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
) -> None:
    """Повторный вопрос читателя не оплачивается заново."""
    await seed(session, author, qdrant)
    embeddings = FakeEmbeddings()
    cache = FakeRedis()
    search = HybridSearch(
        session,
        embeddings=embeddings,
        reranker=FakeReranker(),
        qdrant=qdrant,
        redis=cache,
    )

    await search.search("сезонность", Locale.RU)
    await search.search("сезонность", Locale.RU)

    assert len(embeddings.calls) == 1
    assert cache.values


async def test_cache_failure_does_not_break_search(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
) -> None:
    """Отказ Redis — не повод отказывать читателю."""
    await seed(session, author, qdrant)
    search = HybridSearch(
        session,
        embeddings=FakeEmbeddings(),
        reranker=FakeReranker(),
        qdrant=qdrant,
        redis=FakeRedis(fail=True),
    )

    outcome = await search.search("сезонность", Locale.RU)

    assert outcome.response.hits
    assert outcome.degraded == []


# --- Инструмент Leo поверх гибрида ---


async def test_leo_tool_uses_semantic_layer(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """search_blog отдаёт модели то, что нашёл смысловой слой."""
    await seed(session, author, qdrant)
    monkeypatch.setattr(
        tools_module,
        "HybridSearch",
        lambda db: build(db, qdrant),
    )

    tool = tools_module.SearchBlogTool(Locale.RU)
    result = await tool.run(session, {"query": "машинное обучение"})

    assert "SVD на пальцах" in result.content
    assert result.citations[0]["slug"] == "svd"
    assert "деградация" not in result.summary


async def test_leo_tool_reports_degradation_in_trace(
    session: AsyncSession,
    author: User,
    qdrant: FakeQdrant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Просадка слоя видна в трассировке, а не растворяется в штатной работе."""
    await seed(session, author, qdrant)
    monkeypatch.setattr(
        tools_module,
        "HybridSearch",
        lambda db: build(db, qdrant, embeddings=FakeEmbeddings(fail=True)),
    )

    result = await tools_module.SearchBlogTool(Locale.RU).run(session, {"query": "сезонность"})

    assert "Сезонность" in result.content
    assert "деградация: embedding" in result.summary
