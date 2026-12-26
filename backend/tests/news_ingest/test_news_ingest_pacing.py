"""Чтение чужих страниц: очередь на хост, отказ по темпу и транзакция на время обхода."""

from itertools import pairwise

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.ingest import MAX_PER_HOST, Ingestor
from app.features.news.robots import DEFAULT_DELAY
from app.shared.enums import NewsCandidateState
from tests.news_ingest.ingest_fakes import BODY, PAGE, _seeded, _Site


async def test_pages_of_one_host_are_read_in_turn(session: AsyncSession) -> None:
    """Шесть потоков на один сайт — это двадцать семь отказов из ста пятидесяти.

    Проверяется не длительность паузы, а очередь: одновременных обращений к
    одному хосту быть не должно.
    """
    pages = {"/robots.txt": httpx.Response(200, text="User-agent: *\nAllow: /\n")}
    for index in range(3):
        await _seeded(session, url=f"https://example.com/news/{index}")
        pages[f"/news/{index}"] = httpx.Response(200, text=PAGE.format(body=BODY))

    site = _Site(pages)
    async with httpx.AsyncClient(transport=site) as client:
        await Ingestor(session, client).run()

    article_hits = [when for when, path in site.hits if path.startswith("/news/")]
    gaps = [second - first for first, second in pairwise(article_hits)]
    assert len(article_hits) == 3
    assert all(gap >= DEFAULT_DELAY * 0.9 for gap in gaps), "страницы шли пачкой"


async def test_one_publisher_does_not_take_the_whole_run(session: AsyncSession) -> None:
    """Издатель считает объём, а не частоту, и пауза одна тут не спасает.

    Замер: Anthropic отдаёт страницы подряд с паузой в две секунды и
    отказывает примерно на сто двадцатой, Hugging Face отвечает 429. Сто
    двадцать страниц одного издателя набираются один раз — в первый заход, —
    и разложить этот всплеск на несколько прогонов ничего не стоит.
    """
    for index in range(MAX_PER_HOST + 5):
        await _seeded(session, url=f"https://example.com/news/{index}")
    await session.flush()

    site = _Site({"/robots.txt": httpx.Response(200, text="User-agent: *\nAllow: /\n")})
    async with httpx.AsyncClient(transport=site) as client:
        report = await Ingestor(session, client).run(limit=100)

    assert report.seen == MAX_PER_HOST, "остальные подождут следующего прогона"


async def test_a_refusal_for_pace_stops_the_host_and_keeps_the_page(
    session: AsyncSession,
) -> None:
    """Издатель не публикует свой предел — его узнают, услышав «нет».

    Замер: Anthropic при паузе в две секунды отвечает 403, при шести — уже
    нет. Подбирать число за каждого издателя бессмысленно, поэтому отказ
    закрывает хост до конца прогона, а страницы остаются нетронутыми и
    достаются следующему.
    """
    candidates = [
        await _seeded(session, url=f"https://example.com/news/{index}") for index in range(4)
    ]
    await session.flush()

    site = _Site({"/robots.txt": httpx.Response(200, text="User-agent: *\nAllow: /\n")})
    site._pages.update(
        {f"/news/{index}": httpx.Response(429) for index in range(4)},
    )

    async with httpx.AsyncClient(transport=site) as client:
        report = await Ingestor(session, client).run()

    assert report.postponed == 4
    assert report.failed == 0, "отказ за темп — не приговор странице"
    assert all(item.state is NewsCandidateState.NEW for item in candidates)

    tried = [path for _, path in site.hits if path.startswith("/news/")]
    assert len(tried) == 1, "после первого отказа к хосту не возвращаемся"


async def test_the_transaction_does_not_survive_the_walk_outside(
    session: AsyncSession,
) -> None:
    """Роль приложения обрывается через тридцать секунд простоя в транзакции.

    Предохранитель правильный: забытая транзакция держит блокировки и копит
    мусор в таблицах. Правильным его делает то, что прогон обязан закрывать
    транзакцию перед долгой работой снаружи, — первый живой прогон этого не
    делал и умер на 57-й секунде, не записав ничего.

    Проверяется не временем, а фактом: к моменту первого запроса наружу
    открытой транзакции быть не должно.
    """
    await _seeded(session, url="https://example.com/news/claude-corps")
    seen: list[bool] = []

    class _Watching(_Site):
        """Тот же сайт, но помнит, была ли транзакция открыта."""

        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            seen.append(session.in_transaction())
            return await super().handle_async_request(request)

    site = _Watching(
        {
            "/robots.txt": httpx.Response(200, text="User-agent: *\nAllow: /\n"),
            "/news/claude-corps": httpx.Response(200, text=PAGE.format(body=BODY)),
        },
    )

    async with httpx.AsyncClient(transport=site) as client:
        await Ingestor(session, client).run()

    assert seen, "наружу всё-таки сходили"
    assert not seen[0], "транзакция закрыта до первого запроса наружу"
