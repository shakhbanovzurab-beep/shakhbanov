"""Выгрузка черновика: контракт заголовка файла и связь языковых версий."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.features.news.emit import (
    SEO_DESCRIPTION_MAX,
    SEO_TITLE_MAX,
    EmitError,
    check_body,
    check_form,
    check_slug,
    compose,
    front_matter,
    looks_russian,
    render,
)
from app.features.news.versions import numbers_in, versions_agree
from app.features.news.writing import Article, Meta
from app.features.posts.md_checks import advice, collisions, problems
from app.features.posts.md_files import sift
from app.shared.enums import Locale

#: Дата правки в файлах проверок. Сегодняшняя намеренно: публикация
#: отклоняет дату из будущего, и фиксированная однажды оказалась бы в нём.
UPDATED = datetime.now(UTC).date()

BODY = (
    "15 сентября 2026 года Anthropic выпустила Claude Opus 5 с контекстом "
    "в 2 миллиона токенов.\n\n"
    "## Коротко\n\n"
    "- Anthropic выпустила Claude Opus 5.\n"
    "- Контекст — 2 миллиона токенов.\n\n"
    "## Что произошло\n\n"
    "15 сентября 2026 года Anthropic выпустила модель Claude Opus 5.\n\n"
    "## Чего пока не известно\n\n"
    "Цена для корпоративных клиентов не объявлена.\n"
)


EN_BODY = (
    "Anthropic released Claude Opus 5 on 15 September 2026 with a 2 million "
    "token context window.\n\n"
    "## Key points\n\n"
    "- Anthropic released Claude Opus 5.\n"
    "- The context window is 2 million tokens.\n\n"
    "## What happened\n\n"
    "Anthropic released Claude Opus 5 on 15 September 2026.\n"
)

SOURCES = [("Anthropic: Claude Opus 5", "https://www.anthropic.com/news/claude-opus-5")]


def _article(body: str = BODY) -> Article:
    """Готовая заметка."""
    return Article(
        title="Anthropic выпустила Claude Opus 5",
        lead="Модель доступна в API с 15 сентября 2026 года.",
        key_facts=["Контекст 2 млн токенов"],
        body_md=body,
        used_evidence=[1],
    )


def _meta(slug: str = "anthropic-claude-opus-5") -> Meta:
    """Метаданные для выдачи."""
    return Meta(
        seo_title="Anthropic выпустила Claude Opus 5 с контекстом 2 млн токенов",
        seo_description=(
            "Модель доступна в API с 15 сентября 2026 года, контекст два миллиона токенов."
        ),
        slug=slug,
        keywords=["claude opus 5", "anthropic"],
    )


def test_the_russian_header_carries_the_section() -> None:
    """Раздел объявляет русская версия: он один на обе."""
    head = front_matter(_article(), _meta(), Locale.RU, updated=UPDATED)
    assert "category: Новости" in head
    assert "category_en: News" in head
    assert "category_slug: news" in head
    assert "locale:" not in head


def test_the_english_header_links_to_the_russian_version() -> None:
    """Без `post` публикация завела бы вторую статью вместо второй версии."""
    head = front_matter(
        _article(),
        _meta("anthropic-ships-claude-opus-5"),
        Locale.EN,
        updated=UPDATED,
        russian_slug="anthropic-claude-opus-5",
    )
    assert "post: anthropic-claude-opus-5" in head
    assert "locale: en" in head
    assert "category:" not in head


def test_an_english_version_without_a_parent_is_refused() -> None:
    with pytest.raises(EmitError):
        front_matter(_article(), _meta(), Locale.EN, updated=UPDATED)


def test_a_transliterated_english_slug_is_refused() -> None:
    """Набор латинских букв из кириллицы не значит в выдаче ничего.

    Ни ключевого слова, ни темы — ни человеку, ни краулеру.
    """
    with pytest.raises(EmitError):
        check_slug("psihologiya-narodov", Locale.EN, "psihologiya-narodov")


def test_a_shared_latin_name_may_repeat() -> None:
    """Там, где транслитерировать нечего, адреса вправе совпадать."""
    assert check_slug("deploy-redash", Locale.EN, "deploy-redash") == "deploy-redash"


@pytest.mark.parametrize("bad", ["Заголовок", "Two Words", "trailing-", "--"])
def test_a_slug_must_be_lowercase_latin(bad: str) -> None:
    with pytest.raises(EmitError):
        check_slug(bad, Locale.RU)


def test_a_body_with_a_first_level_heading_is_refused() -> None:
    """Заголовок первого уровня даёт `title`, а не тело."""
    with pytest.raises(EmitError):
        check_body("# Заголовок\n\n## Раздел\n\nТекст\n\n## Второй\n\nТекст")


def test_a_body_without_sections_is_refused() -> None:
    """Из разделов собирается оглавление."""
    with pytest.raises(EmitError):
        check_body("## Единственный\n\nТекст")


def test_long_metadata_is_trimmed_by_code() -> None:
    """Длины проверяет код, а не модель: иначе о нарушении узнаёт гейт."""
    long_meta = Meta(
        seo_title="Очень длинный заголовок " * 4,
        seo_description="Очень длинное описание " * 11,
        slug="test-slug",
        keywords=["a"],
    )
    head = front_matter(_article(), long_meta, Locale.RU, updated=UPDATED)
    title = next(line for line in head.splitlines() if line.startswith("seo_title:"))
    description = next(line for line in head.splitlines() if line.startswith("seo_description:"))
    assert len(title) - len("seo_title: ") - 2 <= SEO_TITLE_MAX
    assert len(description) - len("seo_description: ") - 2 <= SEO_DESCRIPTION_MAX


def test_quotes_in_the_title_do_not_break_the_header() -> None:
    """Заголовок с кавычками — обычное дело в новостях."""
    article = _article()
    article.title = "Microsoft: «люди важнее ИИ»"
    head = front_matter(article, _meta(), Locale.RU, updated=UPDATED)
    assert 'title: "Microsoft: «люди важнее ИИ»"' in head


def test_the_pair_shares_the_file_name(tmp_path: Path) -> None:
    """Имя файла значит ровно одно: `.en.md` — английская версия."""
    del tmp_path
    russian = compose(_article(), _meta(), Locale.RU, updated=UPDATED, sources=SOURCES)
    english = compose(
        _article(EN_BODY),
        _meta("anthropic-ships-claude-opus-5"),
        Locale.EN,
        updated=UPDATED,
        sources=SOURCES,
        russian_slug=russian.slug,
    )

    assert russian.name == "anthropic-claude-opus-5.md"
    assert english.name == "anthropic-claude-opus-5.en.md", (
        "пара делит имя файла: материал собирается из соседних файлов"
    )
    assert english.slug == "anthropic-ships-claude-opus-5", "а адрес у неё свой"
    assert russian.text.startswith("---\n")
    assert "post: anthropic-claude-opus-5" in english.text


def test_the_rendered_file_has_a_header_and_a_body() -> None:
    text = render(_article(), _meta(), Locale.RU, updated=UPDATED, sources=SOURCES)
    head, separator, body = text.partition("---\n\n")
    assert separator, "заголовок отделён от тела"
    assert head.startswith("---\n")
    assert f"updated: {UPDATED.isoformat()}" in head
    assert body.startswith("15 сентября 2026 года")
    assert text.endswith("\n")


def test_an_english_version_written_in_russian_is_caught() -> None:
    """Обе версии пишутся из одного пакета, и такое случается."""
    assert looks_russian("Anthropic выпустила модель")
    assert not looks_russian("Anthropic released a model")


def test_versions_must_agree_on_numbers() -> None:
    """Единственное, что удерживает версии вместе, — общий пакет фактов."""
    russian = "Контекст 2 миллиона токенов, цена 5 долларов."
    same = "Context of 2 million tokens, price of 5 dollars."
    invented = "Context of 2 million tokens, price of 7 dollars."

    assert numbers_in(russian) == {2e6, 5.0}
    assert versions_agree(russian, same)
    assert not versions_agree(russian, invented)


def test_versions_read_thousands_in_their_own_language() -> None:
    """«37,900» по-английски и «37 900» по-русски — одно число.

    Черновик о Gemini 4 Argon 13 октября упал на «версии расходятся», хотя
    обе версии писали одну и ту же пропускную способность.
    """
    russian = "Пропускная способность выросла с 37 900 до 108 000 токенов в секунду, на 35 %."
    english = "Throughput rose from 37,900 to 108,000 tokens per second, up 35%."
    assert numbers_in(russian) == {37_900, 108_000, 35}
    assert numbers_in(english) == {37_900, 108_000, 35}
    assert versions_agree(russian, english)
    assert not versions_agree(russian, english.replace("108,000", "180,000"))


def test_a_number_from_the_sources_may_appear_in_one_version_only() -> None:
    """Версии вправе выбрать разные подробности, но не выдумать новые."""
    russian = "Иск подала семья 14-летнего подростка; выручка — $5,3 млн."
    english = "Revenue topped out at $5.3 million, and the startup raised $193 million."
    source = "A family of a 14-year-old sued. Revenue was $5.3 million; it raised $193 million."
    assert not versions_agree(russian, english)
    assert versions_agree(russian, english, [source])
    assert not versions_agree(russian.replace("14", "15"), english, [source])


def test_a_shorter_version_may_omit_details() -> None:
    """Английская заметка бывает короче, но выдумывать новое не вправе."""
    full = "Контекст 2 миллиона токенов, цена 5 долларов, 82.1 процента."
    short = "Context of 2 million tokens and a price of 5 dollars."
    assert versions_agree(full, short)


def test_a_generated_file_passes_the_content_gate(tmp_path: Path) -> None:
    """Контракт заголовка задан публикацией, и машина обязана ему следовать.

    Проверяется тем же кодом, что и гейт материалов: иначе завелись бы две
    разные правды о том, каким должен быть заголовок статьи, и машина узнавала
    бы о нарушении от гейта — то есть последней.
    """
    russian = compose(_article(), _meta(), Locale.RU, updated=UPDATED, sources=SOURCES)
    english = compose(
        _article(EN_BODY),
        _meta("anthropic-ships-claude-opus-5"),
        Locale.EN,
        updated=UPDATED,
        sources=SOURCES,
        russian_slug=russian.slug,
    )
    for file in (russian, english):
        (tmp_path / file.name).write_text(file.text, encoding="utf-8")

    materials, skipped = sift(sorted(tmp_path.glob("*.md")))

    assert not skipped, "файлы машины не черновики"
    assert len(materials) == 1, "две версии — один материал"
    assert not [item for material in materials for item in problems(material)]
    assert not collisions(materials)


def test_a_generated_file_draws_no_complaints(tmp_path: Path) -> None:
    """Замечания гейта — не отказ, но машина не должна их вызывать.

    Длины для выдачи проверяются кодом при сборке заголовка ровно затем, чтобы
    сюда приходил материал без нареканий.
    """
    russian = compose(_article(), _meta(), Locale.RU, updated=UPDATED, sources=SOURCES)
    (tmp_path / russian.name).write_text(russian.text, encoding="utf-8")
    materials, _ = sift(sorted(tmp_path.glob("*.md")))
    assert not [line for material in materials for line in advice(material)]


def test_a_sources_section_written_by_the_model_is_refused() -> None:
    """Источники собирает код; второй раздел от модели был бы без ссылок (E-13)."""
    body = BODY + "\n## Источники\n\nAnthropic.\n"
    with pytest.raises(EmitError):
        check_body(body)


def test_every_source_carries_the_access_date() -> None:
    """E-13: ссылка на первоисточник — с датой обращения."""
    text = render(_article(), _meta(), Locale.RU, updated=UPDATED, sources=SOURCES)
    line = next(item for item in text.splitlines() if "anthropic.com/news" in item)
    assert line.endswith(f"дата обращения {UPDATED.isoformat()}")


def test_a_note_without_key_points_is_refused() -> None:
    """AI-3: модель пропускала «Коротко», хотя промт его требует."""
    body = BODY.replace("## Коротко", "## Главное")
    with pytest.raises(EmitError, match="Коротко"):
        check_form(body, Locale.RU)


def test_backstage_wording_never_reaches_the_reader() -> None:
    """Первая выпущенная новость сообщала читателю про «пакет фактов»."""
    body = BODY + "\n## Что дальше\n\nПакет фактов не содержит информации о планах.\n"
    with pytest.raises(EmitError, match="служебная"):
        check_form(body, Locale.RU)


def test_the_english_summary_has_its_own_title() -> None:
    check_form(EN_BODY, Locale.EN)
    with pytest.raises(EmitError, match="Key points"):
        check_form(BODY, Locale.EN)
