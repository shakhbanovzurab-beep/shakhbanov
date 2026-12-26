"""Разрез текста на предложения: границы, пропуски и устойчивость номеров."""

import re
from pathlib import Path

import pytest

from app.shared.content import parse_markdown, render_article_html, sanitize_article_html
from app.shared.enums import Locale
from app.shared.segmentation import segment_article, segments_of

#: Каталог материалов блога: проверки идут и на настоящих статьях тоже.
CONTENT_DIR = Path(__file__).resolve().parents[2] / "content" / "posts"


def _render(markdown: str) -> str:
    """Разметка материала до расстановки пометок."""
    return render_article_html(markdown)


def _texts(markdown: str, locale: Locale = Locale.RU) -> list[str]:
    """Озвучиваемые куски материала."""
    return [item.text for item in parse_markdown(markdown, locale).segments]


def test_sentences_become_separate_pieces() -> None:
    long_enough = "Первое предложение достаточной длины, чтобы жить отдельным куском."
    second = "Второе предложение тоже длинное и тоже отдельное само по себе."
    pieces = _texts(f"{long_enough} {second}")
    assert pieces == [long_enough, second]


def test_abbreviation_does_not_end_a_sentence() -> None:
    """«и т. д.» — сокращение, а не конец фразы."""
    text = "Берём выборку, считаем среднее, медиану и т. д. Дальше сравниваем их между собой."
    assert _texts(text) == [text]


def test_year_abbreviation_does_not_end_a_sentence() -> None:
    text = "Книга вышла в 1895 г. и разошлась по всей Европе меньше чем за год."
    assert _texts(text) == [text]


def test_initials_stay_with_the_surname() -> None:
    text = "Эту мысль первым высказал Г. Лебон, и с тех пор её повторяют не читая."
    assert _texts(text) == [text]


def test_short_sentences_merge_into_one_piece() -> None:
    """Односложную фразу отдельным куском не подсвечивают и отдельно не озвучивают."""
    pieces = _texts("Он писал. Автор остался в тени.")
    assert pieces == ["Он писал. Автор остался в тени."]


def test_code_blocks_are_not_spoken() -> None:
    pieces = _texts("Ставим пакет одной командой сборки.\n\n```bash\nuv add httpx\n```\n")
    assert pieces == ["Ставим пакет одной командой сборки."]
    assert all("uv add" not in piece for piece in pieces)


def test_display_math_is_not_spoken() -> None:
    pieces = _texts("Шаг градиентного спуска задан так.\n\n$$x_{k+1} = x_k - \\eta \\nabla f$$\n")
    assert pieces == ["Шаг градиентного спуска задан так."]


def test_inline_math_drops_out_but_sentence_survives() -> None:
    """Формулу вслух не читают, фразу вокруг неё — читают."""
    pieces = _texts("Шаг $\\eta$ выбирают маленьким, иначе спуск разойдётся на первом же шаге.")
    assert len(pieces) == 1
    assert "eta" not in pieces[0]
    assert pieces[0].startswith("Шаг")
    assert pieces[0].endswith("шаге.")


def test_widget_anchor_is_not_spoken() -> None:
    pieces = _texts('Посмотрим на спуск вживую.\n\n::: widget gradient-descent {"eta": 0.05}\n:::\n')
    assert pieces == ["Посмотрим на спуск вживую."]


def test_tables_are_not_spoken() -> None:
    """Таблица подряд — поток чисел без заголовков колонок."""
    markdown = "Сводка по разделам приведена ниже.\n\n| Год | Тираж |\n| --- | --- |\n| 1895 | 1000 |\n"
    assert _texts(markdown) == ["Сводка по разделам приведена ниже."]


def test_numbers_are_sequential_across_the_document() -> None:
    parsed = parse_markdown(
        "## Первый раздел\n\nАбзац первый достаточной длины для отдельного куска.\n\n"
        "## Второй раздел\n\nАбзац второй такой же длины и тоже отдельный кусок.\n",
        Locale.RU,
    )
    assert [item.index for item in parsed.segments] == list(range(len(parsed.segments)))


def test_marks_round_trip_through_stored_html() -> None:
    """Из разметки восстанавливаются те же куски вместе со структурой."""
    parsed = parse_markdown(
        "## Заголовок раздела\n\nПервая фраза абзаца достаточной длины для куска. "
        "Вторая фраза того же абзаца тоже достаточно длинная.\n",
        Locale.RU,
    )
    restored = segments_of(parsed.html)
    assert [(s.index, s.text, s.block, s.closes_block) for s in restored] == [
        (s.index, s.text, s.block, s.closes_block) for s in parsed.segments
    ]


def test_marks_do_not_swallow_the_space_after_a_full_stop() -> None:
    """Подсветка кончается точкой, а не тянется хвостом до следующей фразы.

    Граница предложения ставится после пробела, и пробел достаётся
    закончившейся фразе. В речи он не значит ничего, а на экране значит:
    подсвеченный кусок вытягивался за точку до первой буквы следующей фразы.
    """
    html = _render("Первая фраза достаточной длины для куска. Вторая фраза тоже достаточно длинная.")
    marked = segment_article(html, Locale.RU).html
    assert re.search(r'<span data-s="\d+">\s', marked) is None
    assert re.search(r"\s</span>", marked) is None
    # Пробел между фразами остаётся в разметке, но не принадлежит ни одной.
    assert "</span> <span" in marked


def test_heading_is_its_own_piece() -> None:
    parsed = parse_markdown("## Врач, который взялся за народы\n\nТекст раздела.\n", Locale.RU)
    assert parsed.segments[0].text == "Врач, который взялся за народы"
    assert parsed.segments[0].is_heading
    assert parsed.segments[0].closes_block


def test_marks_survive_sanitising() -> None:
    """Очистка не вырезает пометки: иначе повторный прогон терял бы номера."""
    parsed = parse_markdown("Одна достаточно длинная фраза для отдельного куска.", Locale.RU)
    assert 'data-s="0"' in sanitize_article_html(parsed.html)


def test_marks_cross_inline_tags_with_one_number() -> None:
    """Фраза с выделением внутри — один кусок, помеченный несколькими пометками."""
    out = segment_article("<p>Он писал <em>много</em> и быстро, почти не переписывая.</p>", Locale.RU)
    assert len(out.segments) == 1
    assert out.html.count('data-s="0"') > 1
    assert out.segments[0].text == "Он писал много и быстро, почти не переписывая."


def test_broken_sentence_marks_where_each_piece_sits() -> None:
    """Скругляются только внешние углы, и для этого нужно знать края фразы.

    Фраза с выделением внутри разложена на несколько пометок. Скруглить
    каждую значило бы поставить на стыках защемления вместо мягких краёв.
    """
    out = segment_article(
        "<p>Он писал <em>много</em> и быстро, почти не переписывая.</p>",
        Locale.RU,
    )
    assert len(out.segments) == 1
    assert out.html.count('data-s-part="open"') == 1
    assert out.html.count('data-s-part="mid"') == 1
    assert out.html.count('data-s-part="close"') == 1


def test_whole_sentence_carries_no_position_mark() -> None:
    """Цельная фраза — и начало, и конец: помечать место незачем.

    Атрибут на каждой фразе статьи — это килобайты разметки ради того, что
    выводится из его отсутствия.
    """
    out = segment_article("<p>Одна цельная фраза достаточной длины для куска.</p>", Locale.RU)
    assert len(out.segments) == 1
    assert "data-s-part" not in out.html


def test_english_abbreviations_use_their_own_list() -> None:
    text = "The idea goes back to Dr. Le Bon, and people still repeat it without reading him."
    assert _texts(text, Locale.EN) == [text]


def test_every_character_of_the_block_lands_in_some_piece() -> None:
    """Разбиение покрывает текст целиком: непомеченного текста не остаётся."""
    source = "Первое предложение достаточной длины. Второе предложение такой же длины. Третье."
    out = segment_article(f"<p>{source}</p>", Locale.RU)
    assert "".join(item.text for item in out.segments).replace(" ", "") == source.replace(" ", "")


# --- Разметка не должна меняться нигде, кроме пометок ---

#: Пометка никогда не пересекает тег: она оборачивает кусок одного текстового
#: узла. Поэтому снять её можно ровно этим выражением.
_MARK_RE = re.compile(r'<span data-s="\d+"(?: data-s-part="\w+")?>([^<]*)</span>')


def _demarked(html: str) -> str:
    """Разметка без пометок предложений."""
    previous = ""
    while previous != html:
        previous = html
        html = _MARK_RE.sub(r"\1", html)
    return html


@pytest.mark.parametrize(
    "markdown",
    [
        'Виджет в тексте.\n\n::: widget gradient-descent {"eta": 0.05, "steps": 30}\n:::\n',
        "Команда ставится так.\n\n```bash\nuv add httpx && echo \"готово\"\n```\n",
        "Формула $\\eta$ и выносная.\n\n$$\\frac{1}{2}\\sum_{i=1}^{n} x_i$$\n",
        "Таблица.\n\n| Год | Тираж |\n| --- | --- |\n| 1895 | 1000 |\n",
        "Ссылка на [страницу](https://example.com/?a=1&b=2) и код `x & y` внутри фразы.",
        "Задачи:\n\n- [x] первый пункт\n- [ ] второй пункт\n",
        "Цитата.\n\n> Характер народа, но не его ум, определяет его развитие.\n",
    ],
)
def test_only_marks_are_added(markdown: str) -> None:
    """Снятие пометок обязано вернуть ровно ту разметку, что была до них."""
    plain = _render(markdown)
    marked = segment_article(plain, Locale.RU).html
    assert _demarked(marked) == plain


def test_widget_anchor_survives_byte_for_byte() -> None:
    """Якорь виджета ищется на фронтенде точным выражением.

    Прежняя версия разбора печатала дерево заново: порядок атрибутов менялся,
    кавычки становились одинарными, `&quot;` разворачивались. Якорь переставал
    совпадать, и весь интерактив статьи молча исчезал.
    """
    plain = _render('::: widget gradient-descent {"eta": 0.05}\n:::\n')
    assert "&quot;eta&quot;: 0.05" in plain
    assert plain in segment_article(plain, Locale.RU).html


def test_real_articles_keep_their_markup() -> None:
    """То же самое на настоящих материалах блога, а не на выдержках."""
    for path in sorted(CONTENT_DIR.glob("*.md")):
        locale = Locale.EN if path.name.endswith(".en.md") else Locale.RU
        plain = _render(path.read_text().split("---", 2)[2])
        marked = segment_article(plain, locale).html
        assert _demarked(marked) == plain, path.name
        assert marked != plain, path.name
