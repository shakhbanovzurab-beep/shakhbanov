"""Разбор Markdown и извлечение контентных признаков."""

import json
import re
from html import unescape

from app.shared.content import excerpt, parse_markdown, render_user_markdown, sanitize_article_html
from app.shared.enums import Locale
from app.shared.seo_text import SEO_DESCRIPTION_LIMIT, seo_description


def test_parses_headings_into_toc() -> None:
    parsed = parse_markdown("# Титул\n\n## Первый\n\nтекст\n\n### Второй\n\nтекст", Locale.RU)
    assert [h.title for h in parsed.headings] == ["Первый", "Второй"]
    assert [h.level for h in parsed.headings] == [2, 3]
    assert parsed.headings[0].anchor == "pervyi"


def test_duplicate_headings_get_unique_anchors() -> None:
    parsed = parse_markdown("## Разбор\n\nа\n\n## Разбор\n\nб", Locale.RU)
    anchors = [h.anchor for h in parsed.headings]
    assert anchors == ["razbor", "razbor-1"]
    assert len(set(anchors)) == len(anchors)


def test_counts_code_and_math_blocks() -> None:
    markdown = "текст\n\n```python\nx = 1\n```\n\n$$a^2 + b^2$$\n\n```sql\nSELECT 1;\n```"
    parsed = parse_markdown(markdown, Locale.RU)
    assert parsed.code_block_count == 2
    assert parsed.math_block_count == 1


def test_reading_time_scales_with_length() -> None:
    short = parse_markdown("слово " * 100, Locale.RU)
    long = parse_markdown("слово " * 2000, Locale.RU)
    assert short.reading_time_minutes < long.reading_time_minutes
    assert short.reading_time_minutes >= 1


def test_difficulty_is_bounded() -> None:
    trivial = parse_markdown("привет", Locale.RU)
    dense = parse_markdown("слово " * 5000 + "\n\n```py\nx\n```\n" * 20 + "$$x$$\n" * 10, Locale.RU)
    assert trivial.difficulty == 1
    assert dense.difficulty == 5


def test_excerpt_cuts_on_word_boundary() -> None:
    text = "<p>Первое предложение материала. Второе предложение материала.</p>"
    result = excerpt(text, limit=25)
    assert result.endswith("…")
    assert len(result) <= 26
    assert "  " not in result


def test_code_is_highlighted_with_line_markers() -> None:
    """Макет требует подсветку и нумерацию строк."""
    parsed = parse_markdown("```python\nimport pandas as pd\nx = 1\n```", Locale.RU)

    assert 'class="codeblk"' in parsed.html
    assert 'data-lang="python"' in parsed.html
    # Каждая строка — отдельный элемент: номера рисует CSS-счётчик.
    assert parsed.html.count('class="cl"') == 2
    # Между строками нет перевода строки: .cl блочный, и \n внутри <pre>
    # рисовал бы вторую пустую строку, удваивая интерлиньяж.
    assert "</span>\n" not in parsed.html
    assert 'class="kn"' in parsed.html


def test_run_turns_the_fence_into_a_widget() -> None:
    """Слово `run` в ограде отдаёт блок компоненту с кнопкой запуска."""
    parsed = parse_markdown("```python run\nprint(1)\n```", Locale.RU)

    assert 'data-widget="runnable-code"' in parsed.html
    # Разметки кода в таком блоке нет: её рисует фронтенд по токенам.
    assert '<pre class="codeblk"' not in parsed.html


def test_runnable_block_carries_code_and_tokens() -> None:
    """Код уезжает целым: его копируют и отправляют в песочницу."""
    parsed = parse_markdown("```python run\nprint(1)\n```", Locale.RU)
    raw = re.search(r'data-props="([^"]*)"', parsed.html)
    assert raw is not None

    props = json.loads(unescape(raw.group(1)))
    assert props["lang"] == "python"
    assert props["code"] == "print(1)\n"
    # Подсветка приезжает токенами с теми же классами, что и в обычных блоках.
    assert props["tokens"] == [[["nb", "print"], ["p", "("], ["mi", "1"], ["p", ")"]]]


def test_runnable_anchor_is_not_wrapped_in_a_code_block() -> None:
    """Якорь стоит сам по себе, а не внутри <pre><code>.

    markdown-it отдаёт результат подсветки как есть только если тот начинается
    с `<pre`, иначе заворачивает его. Завёрнутый якорь фронтенд вырезал из
    обёртки, и на месте блока оставался пустой стилизованный `<pre>`.
    """
    parsed = parse_markdown("```python run\nprint(1)\n```", Locale.RU)

    assert parsed.html.lstrip().startswith('<div class="art-widget"')
    assert "<pre" not in parsed.html
    assert "<code" not in parsed.html


def test_plain_fence_stays_a_code_block() -> None:
    parsed = parse_markdown("```python\nprint(1)\n```", Locale.RU)

    assert "runnable-code" not in parsed.html
    assert '<pre class="codeblk" data-lang="python">' in parsed.html


def test_run_is_ignored_where_the_sandbox_cannot_help() -> None:
    """Запускает только песочница Python: кнопка над SQL ничего не сделает."""
    parsed = parse_markdown("```sql run\nSELECT 1\n```", Locale.RU)

    assert "runnable-code" not in parsed.html


def test_runnable_block_survives_sanitising() -> None:
    """Очистка не вправе снять якорь: без него блок пропадёт у всех статей."""
    parsed = parse_markdown("```python run\nprint(1)\n```", Locale.RU)

    assert 'data-widget="runnable-code"' in sanitize_article_html(parsed.html)


def test_unknown_language_falls_back_to_plain_code() -> None:
    parsed = parse_markdown("```неведомыйязык\nтекст\n```", Locale.RU)

    assert "<code" in parsed.html
    assert "текст" in parsed.html


def test_highlighting_escapes_markup_inside_code() -> None:
    """Подсветка не должна открывать путь для разметки из кода."""
    parsed = parse_markdown('```python\nx = "<script>alert(1)</script>"\n```', Locale.RU)

    assert "<script>" not in parsed.html
    assert "&lt;script&gt;" in parsed.html


def test_math_is_left_for_katex() -> None:
    """Формулы не разбираются на сервере: разметку из них собирает фронтенд."""
    parsed = parse_markdown("Шаг $\\eta$ мал.\n\n$$x^{(k+1)} = x^{(k)} - \\eta \\nabla f$$", Locale.RU)

    assert '<span class="math inline">\\eta</span>' in parsed.html
    assert '<div class="math block">' in parsed.html
    assert "\\nabla f" in parsed.html


def test_math_content_is_escaped() -> None:
    """Формула попадает в HTML как текст, а не как разметка."""
    parsed = parse_markdown("$a < b$ и $$c & d$$", Locale.RU)

    assert "a &lt; b" in parsed.html
    assert "c &amp; d" in parsed.html


def test_widget_directive_becomes_anchor() -> None:
    parsed = parse_markdown('::: widget gradient-descent {"eta": 0.05}\n:::', Locale.RU)

    assert 'data-widget="gradient-descent"' in parsed.html
    assert "&quot;eta&quot;: 0.05" in parsed.html


def test_widget_without_props_gets_empty_object() -> None:
    parsed = parse_markdown("::: widget gradient-descent\n:::", Locale.RU)

    assert 'data-props="{}"' in parsed.html


def test_broken_widget_props_do_not_break_rendering() -> None:
    """Опечатка в параметрах не должна ронять сохранение материала."""
    parsed = parse_markdown("::: widget gradient-descent {сломано}\n:::", Locale.RU)

    assert 'data-widget="gradient-descent"' in parsed.html
    assert 'data-props="{}"' in parsed.html


def test_unknown_widget_name_stays_plain_block() -> None:
    """Имя не из пространства слагов виджетом не считается."""
    parsed = parse_markdown("::: widget Плохое Имя\n:::", Locale.RU)

    assert "data-widget" not in parsed.html


def test_comments_get_neither_math_nor_widgets() -> None:
    """Комментарии пишут посетители: ни формул, ни виджетов им не положено."""
    html = render_user_markdown("$$x$$\n\n::: widget gradient-descent\n:::")

    assert "math" not in html
    assert "data-widget" not in html


# --- Описание страницы для выдачи ---
#
# Поле `seo_description` было заполнено у всех переводов, и проверка на этом
# заканчивалась. У одного материала в нём лежала 295-символьная склейка
# заголовка H2 с первым предложением тела: генератор заменял все теги
# пробелом и резал результат по счётчику символов.


def test_description_does_not_glue_heading_to_body() -> None:
    """Заголовок не становится началом первой фразы описания."""
    html = "<h2>Откуда модель знает, куда крутить ручки</h2><p>Возьмите любую модель.</p>"
    assert seo_description(html) == "Возьмите любую модель."


def test_description_skips_headings_entirely() -> None:
    """Заголовок — не предложение, и в описании ему делать нечего."""
    html = "<h1>Заголовок</h1><h2>Подзаголовок</h2><p>Текст материала.</p>"
    assert seo_description(html) == "Текст материала."


def test_description_breaks_on_sentence_boundary() -> None:
    """Обрыв идёт по концу предложения, а не по счётчику символов."""
    html = "<p>" + ("Первое предложение. " * 3) + "И ещё длинное продолжение мысли." + "</p>"
    result = seo_description(html, limit=60)
    assert result.endswith("."), result
    assert "…" not in result
    assert len(result) <= 60


def test_description_falls_back_to_word_boundary() -> None:
    """Без границы предложения обрыв идёт по слову и помечается многоточием."""
    result = seo_description("<p>" + "словодлинное " * 30 + "</p>", limit=50)
    assert result.endswith("…")
    assert len(result) <= 51
    assert not result[:-1].endswith(" ")


def test_description_respects_the_limit() -> None:
    """Ни при каком входе описание не длиннее объявленного лимита."""
    for html in ("<p>Коротко.</p>", "<p>" + "а" * 5_000 + "</p>", "<h2>Только заголовок</h2>"):
        assert len(seo_description(html)) <= SEO_DESCRIPTION_LIMIT + 1


def test_description_of_empty_body_is_empty() -> None:
    """Пустое тело даёт пустое описание, а не мусор."""
    assert seo_description("") == ""
    assert seo_description("<h2>Только заголовок</h2>") == ""
