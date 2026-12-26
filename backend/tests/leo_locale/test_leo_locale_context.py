"""Языковая изоляция того, что агент знает до первого слова модели.

Системный промпт, снимок страницы, карточки наборов данных, мысли в шапке —
всё это доезжает до модели или до читателя раньше ответа и потому тоже
принадлежит языковой версии.
"""

import re

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.lab import datasets
from app.features.lab.dataset_schemas import DatasetSchema
from app.features.lab.datasets_en import schema_in, summary_in
from app.features.lab.schemas import LabExerciseBrief
from app.features.leo.graph.nodes.observe import system_prompt
from app.features.leo.models import SystemPrompt
from app.features.leo.moods import _parse
from app.features.leo.page import LabBlockSnapshot, PageContext
from app.features.leo.page_locale import page_in
from app.features.leo.prompts import default_prompt
from app.features.posts.models import Post
from app.shared.enums import Locale

CYRILLIC = re.compile(r"[А-Яа-яЁё]")


async def test_each_version_gets_its_own_active_prompt(session: AsyncSession) -> None:
    """Русский промпт из админки не достаётся английскому диалогу."""
    session.add(SystemPrompt(version=1, is_active=True, content="Промпт из админки"))
    await session.commit()

    assert await system_prompt(session, Locale.RU) == "Промпт из админки"
    assert await system_prompt(session, Locale.EN) == default_prompt(Locale.EN)

    session.add(
        SystemPrompt(version=2, is_active=True, locale=Locale.EN, content="Prompt from admin"),
    )
    await session.commit()

    assert await system_prompt(session, Locale.EN) == "Prompt from admin"
    assert await system_prompt(session, Locale.RU) == "Промпт из админки"


def test_the_english_default_prompt_has_no_russian() -> None:
    """Английская модель учится по английскому промпту — целиком."""
    assert not CYRILLIC.search(default_prompt(Locale.EN))
    assert "stl-decomposition" not in default_prompt(Locale.EN)
    assert "Answer only in English" in default_prompt(Locale.EN)
    assert "Отвечай только по-русски" in default_prompt(Locale.RU)


async def test_the_page_names_the_article_of_the_reader_version(
    session: AsyncSession,
    bilingual: Post,
) -> None:
    """Заголовок и слаг статьи — из каталога, а не со страницы."""
    page = PageContext(
        route="/en/blog/ponyatie-vektora-en",
        article_slug="ponyatie-vektora",
        article_title="Понятие вектора",
    )

    own = await page_in(session, page, Locale.EN)

    assert own is not None
    assert own.article_slug == "ponyatie-vektora-en"
    assert own.article_title == "What is a vector"


async def test_an_article_without_the_reader_version_is_not_on_the_page(
    session: AsyncSession,
    russian_only: Post,
) -> None:
    page = PageContext(
        route="/en/blog/whatever",
        article_slug="lebon-psihologiya-narodov-i-mass",
        article_title="Лебон. Психология народов и масс",
    )

    own = await page_in(session, page, Locale.EN)

    assert own is not None
    assert own.article_slug is None
    assert own.article_title is None


async def test_a_russian_exercise_is_not_retold_on_the_english_page(session: AsyncSession) -> None:
    """Задание есть, но его русское условие английскому читателю не цитируется."""
    block = LabBlockSnapshot(
        id="ex1",
        kind="exercise",
        title="Актёры 1977 года",
        language="sql",
        exercise=LabExerciseBrief(
            id="sql-actors",
            title="Актёры 1977 года",
            statement="Найдите актёров, снимавшихся в 1977 году.",
            requirements=["Отсортируйте по фамилии"],
        ),
    )
    page = PageContext(route="/en/lab", blocks=[block])

    english = await page_in(session, page, Locale.EN)
    russian = await page_in(session, page.model_copy(update={"route": "/lab"}), Locale.RU)

    assert english is not None
    assert russian is not None
    assert not CYRILLIC.search(english.model_dump_json())
    assert english.blocks[0].exercise is not None
    assert russian.blocks[0] == block


def test_dataset_texts_have_an_english_version() -> None:
    """Каждая карточка каталога и каждая оговорка — со своим английским текстом."""
    for summary in datasets.summaries():
        english = summary_in(summary, Locale.EN)
        assert english.note, summary.id
        assert not CYRILLIC.search(english.title + english.note), summary.id

        schema = schema_in(datasets.pending_schema(summary), Locale.EN)
        assert not CYRILLIC.search(schema.model_dump_json()), summary.id

        described = DatasetSchema(**summary.model_dump(), caveats=datasets.caveats_of(summary.id))
        english_schema = schema_in(described, Locale.EN)
        assert len(english_schema.caveats) == len(described.caveats), summary.id
        assert not CYRILLIC.search(english_schema.model_dump_json()), summary.id


def test_thoughts_in_the_wrong_script_are_dropped() -> None:
    """Мысль не на языке пула в шапку не попадает."""
    answer = '["Do charts dream?", "Графики видят сны?", "Data is calm today."]'

    assert _parse(answer, Locale.EN) == ["Do charts dream?", "Data is calm today."]
    assert _parse(answer, Locale.RU) == ["Графики видят сны?"]
