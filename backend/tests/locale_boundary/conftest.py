"""Каталог на границе языков: один материал только по-русски, один — на обоих.

Русского материала в английской версии сайта нет нигде: ни в ленте, ни в
счётчиках, ни в похожих, ни в фиде, ни в карте. Каждая проверка этого набора
ищет русский материал там, куда он раньше проникал подстановкой перевода.
"""

from dataclasses import dataclass

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.posts.models import Post
from app.models import Category, Series, User
from tests.conftest import make_post


@dataclass(frozen=True, slots=True)
class Catalogue:
    """Два материала одного раздела и одной серии."""

    russian_only: Post
    bilingual: Post


@pytest.fixture
async def catalogue(
    session: AsyncSession,
    author: User,
    category: Category,
    series: Series,
) -> Catalogue:
    """Русский материал и материал с обеими версиями."""
    russian_only = await make_post(
        session,
        author,
        slug="tolko-po-russki",
        title_ru="Только по-русски",
        category=category,
        series=series,
        series_position=1,
        views=500,
        trending=5.0,
    )
    bilingual = await make_post(
        session,
        author,
        slug="na-dvuh-yazykah",
        title_ru="На двух языках",
        title_en="In two languages",
        category=category,
        series=series,
        series_position=2,
    )
    return Catalogue(russian_only=russian_only, bilingual=bilingual)
