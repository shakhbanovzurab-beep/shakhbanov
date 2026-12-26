"""Языковая изоляция: серии и рекомендации не пересекают границу языка."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category, Series, User
from tests.conftest import make_post
from tests.leo_locale.conftest import BODY, EN_TOOLS, RU_TOOLS


async def test_series_lists_only_the_reader_version(
    session: AsyncSession,
    author: User,
    series: Series,
    category: Category,
) -> None:
    """Серия — это порядок чтения, и чужая страница в нём не стоит.

    Пропуск важнее подстановки: материал, которого читателю не прочесть,
    оборвал бы ему путь ровно посередине.
    """
    await make_post(
        session,
        author,
        slug="stl-decomposition",
        title_ru="STL-разложение",
        title_en="STL decomposition",
        category=category,
        series=series,
        series_position=1,
        body_md=BODY,
    )
    await make_post(
        session,
        author,
        slug="arima-praktika",
        title_ru="ARIMA на практике",
        category=category,
        series=series,
        series_position=2,
        body_md=BODY,
    )
    await session.refresh(series, ["posts"])

    ru = await RU_TOOLS["list_series"].run(session, {"series_slug": series.slug})
    en = await EN_TOOLS["list_series"].run(session, {"series_slug": series.slug})

    assert "STL-разложение" in ru.content
    assert "ARIMA на практике" in ru.content
    assert "STL decomposition" in en.content
    # Русского материала в английском составе серии нет вовсе — ни заголовком,
    # ни слагом.
    assert "ARIMA" not in en.content
    assert "arima-praktika" not in en.content
    assert [item["slug"] for item in en.citations] == ["stl-decomposition-en"]
    assert "Time series from scratch" in en.content


async def test_series_without_the_reader_version_does_not_exist_for_him(
    session: AsyncSession,
    author: User,
    series: Series,
) -> None:
    """Серия целиком из чужих материалов для читателя не существует.

    Отказ тот же, что у несуществующей серии: «на этом языке пусто» сообщало
    бы, что на другом языке материалы есть, и отправляло бы читателя туда.
    """
    await make_post(
        session,
        author,
        slug="arima-praktika",
        title_ru="ARIMA на практике",
        series=series,
        series_position=1,
        body_md=BODY,
    )
    await session.refresh(series, ["posts"])

    result = await EN_TOOLS["list_series"].run(session, {"series_slug": series.slug})

    missing = await EN_TOOLS["list_series"].run(session, {"series_slug": "no-such-series"})

    assert "ARIMA" not in result.content
    assert result.citations == []
    assert result.content == missing.content.replace("no-such-series", series.slug)
    assert "language" not in result.content


async def test_recommendations_do_not_cross_the_border(
    session: AsyncSession,
    author: User,
    category: Category,
) -> None:
    """Рекомендация — совет пойти читать, и вести он может только к своему.

    Рекомендатель отбирает кандидатов по истории чтения и близости векторов,
    а холодный старт — по свежести и популярности; языка ни один из них не
    знает. Отсев стоит на границе агента, поэтому английскому читателю
    русский материал не попадает даже в холодном старте, где берётся весь
    каталог подряд.
    """
    await make_post(
        session,
        author,
        slug="ponyatie-vektora",
        title_ru="Понятие вектора",
        title_en="What is a vector",
        category=category,
        body_md=BODY,
    )
    await make_post(
        session,
        author,
        slug="lebon-psihologiya-narodov-i-mass",
        title_ru="Лебон. Психология народов и масс",
        category=category,
        body_md=BODY,
    )

    result = await EN_TOOLS["recommend_next"].run(session, {"limit": 3})

    assert "What is a vector" in result.content
    assert "Лебон" not in result.content
    assert [item["slug"] for item in result.citations] == ["ponyatie-vektora-en"]
