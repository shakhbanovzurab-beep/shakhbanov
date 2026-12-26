"""Разбор markdown-ответа модели в блоки контракта.

Проверяется то, что видит читатель: из какой разметки получается какой блок.
Внутреннее устройство разбора тестами не закрепляется — оно вправе меняться,
пока словарь разметки из системного промпта даёт те же блоки.
"""

from app.features.leo import composer
from app.features.leo.blocks import (
    MAX_TABLE_ROWS,
    Block,
    ChartBlock,
    CodeBlock,
    MathBlock,
    QuoteBlock,
    TableBlock,
    TextBlock,
)
from app.shared.enums import Locale


def compose(answer: str) -> list[Block]:
    """Разбор русского ответа: подписи таблиц — на языке читателя."""
    return composer.compose(answer, Locale.RU)


def compose_stream(answer: str) -> tuple[list[Block], str]:
    """Потоковый разбор русского ответа."""
    return composer.compose_stream(answer, Locale.RU)


# --- Пустой и простой ответ ---


def test_empty_answer_yields_nothing() -> None:
    """Пустой ответ не превращается в пустой пузырь."""
    assert compose("   \n\n  ") == []


def test_plain_prose_stays_one_text_block() -> None:
    blocks = compose("Начните с серии «Временные ряды с нуля».\nПервые три материала подойдут.")

    assert len(blocks) == 1
    assert isinstance(blocks[0], TextBlock)
    assert blocks[0].role == "assistant"
    assert blocks[0].text.endswith("подойдут.")


# --- Код ---


def test_python_fence_becomes_runnable_code_block() -> None:
    blocks = compose("```python\nprint(1)\n```")

    assert len(blocks) == 1
    assert blocks[0].lang == "python"
    assert blocks[0].code == "print(1)"
    assert blocks[0].runnable is True


def test_sql_fence_is_runnable_too() -> None:
    assert compose("```sql\nSELECT 1\n```")[0].runnable is True


def test_other_languages_are_read_only() -> None:
    """Кнопку запуска получают только те языки, что умеет песочница."""
    blocks = compose("```bash\nls -la\n```")

    assert blocks[0].lang == "bash"
    assert blocks[0].runnable is False


def test_fence_without_language_is_kept_as_text_code() -> None:
    blocks = compose("```\nпсевдокод\n```")

    assert blocks[0].lang == "text"
    assert blocks[0].runnable is False


def test_title_follows_the_language() -> None:
    blocks = compose("```python STL-разложение\nres = fit()\n```")

    assert blocks[0].title == "STL-разложение"
    assert blocks[0].code == "res = fit()"


def test_fence_body_keeps_blank_lines_and_markup() -> None:
    """Внутри ограды разбор не работает: там код, а не разметка."""
    blocks = compose("```python\na = 1\n\n# | не | таблица |\n```")

    assert len(blocks) == 1
    assert blocks[0].code == "a = 1\n\n# | не | таблица |"


def test_longer_fence_closes_a_nested_one() -> None:
    """Ограда закрывается только оградой не короче открывающей."""
    blocks = compose("````markdown\n```python\nprint(1)\n```\n````")

    assert len(blocks) == 1
    assert blocks[0].code == "```python\nprint(1)\n```"


def test_unclosed_fence_still_yields_a_block() -> None:
    """Модель обрывает ответ на лимите токенов — код не должен пропадать."""
    blocks = compose("```python\nprint(1)")

    assert len(blocks) == 1
    assert blocks[0].code == "print(1)"
    assert blocks[0].runnable is True


# --- Формулы ---


def test_display_math_between_dollars() -> None:
    blocks = compose("$$\ny(t) = T(t) + S(t)\n$$")

    assert blocks == [MathBlock(latex="y(t) = T(t) + S(t)")]


def test_math_on_a_single_line() -> None:
    assert compose("$$E = mc^2$$")[0].latex == "E = mc^2"


def test_closing_fence_glued_to_the_last_line() -> None:
    """Ограда, дописанная в конец строки, всё равно закрывает блок.

    Модель так делает регулярно. Пока такая строка считалась содержимым,
    следующая открывающая ограда читалась как закрывающая и чётность
    переворачивалась до конца ответа: проза оказывалась в блоках кода, а
    формулы вываливались в текст сырым TeX.
    """
    blocks = compose(
        "```math Предел\n"
        "\\lim_{x \\to 0} \\frac{\\sin x}{x} = 1```\n"
        "```math Ряд\n"
        "e^x = \\sum_{n=0}^{\\infty} \\frac{x^n}{n!}\n"
        "```\n"
        "**Ряды**",
    )

    assert blocks == [
        MathBlock(latex="\\lim_{x \\to 0} \\frac{\\sin x}{x} = 1", caption="Предел"),
        MathBlock(latex="e^x = \\sum_{n=0}^{\\infty} \\frac{x^n}{n!}", caption="Ряд"),
        TextBlock(role="assistant", text="**Ряды**"),
    ]


def test_fence_with_a_language_does_not_close_a_block() -> None:
    """Ограда с языком объявляет блок, а не закрывает открытый."""
    blocks = compose("```text\n```python\nprint(1)\n```")

    assert len(blocks) == 1
    assert blocks[0].lang == "text"
    assert blocks[0].code == "```python\nprint(1)"


def test_display_math_between_latex_brackets() -> None:
    """Читатель и модель пишут выносную формулу и скобками LaTeX."""
    blocks = compose("Итог:\n\\[\ny(t) = T(t) + S(t)\n\\]")

    assert blocks[-1] == MathBlock(latex="y(t) = T(t) + S(t)")


def test_latex_brackets_on_a_single_line() -> None:
    assert compose("\\[E = mc^2\\]") == [MathBlock(latex="E = mc^2")]


def test_unclosed_math_stays_text() -> None:
    """Одинокая обёртка — обычный текст: терять строку ответа нельзя."""
    blocks = compose("$$\ny = kx + b")

    assert blocks == [TextBlock(role="assistant", text="$$\ny = kx + b")]


def test_math_fence_carries_the_caption() -> None:
    blocks = compose("```math Аддитивная декомпозиция\ny = T + S\n```")

    assert blocks == [MathBlock(latex="y = T + S", caption="Аддитивная декомпозиция")]


def test_latex_is_stored_without_dollar_wrappers() -> None:
    """Контракт: поле latex уходит на фронт без обёрток."""
    assert not compose("$$x^2$$")[0].latex.startswith("$")


def test_unclosed_dollars_stay_plain_text() -> None:
    blocks = compose("$$ незакрытая формула\nи продолжение абзаца")

    assert len(blocks) == 1
    assert isinstance(blocks[0], TextBlock)


# --- Таблицы ---


def test_pipe_table_becomes_table_block() -> None:
    blocks = compose(
        "| m | n | avg_y |\n|---|---|-------|\n| 2026-07 | 31 | 184.2 |\n| 2026-06 | 30 | 176.0 |",
    )

    assert isinstance(blocks[0], TableBlock)
    assert blocks[0].columns == ["m", "n", "avg_y"]
    assert blocks[0].rows == [["2026-07", 31, 184.2], ["2026-06", 30, 176.0]]


def test_ragged_row_is_padded_to_the_header() -> None:
    """Недостающие ячейки добиваются пустыми, иначе таблица едет по колонкам."""
    blocks = compose("| a | b | c |\n|---|---|---|\n| 1 |\n")

    assert blocks[0].rows == [[1, None, None]]


def test_long_table_is_truncated_by_the_contract() -> None:
    rows = "\n".join(f"| {i} | {i * 2} |" for i in range(30))
    blocks = compose(f"| n | n2 |\n|---|----|\n{rows}")

    assert len(blocks[0].rows) == MAX_TABLE_ROWS
    assert "ещё 10 строк" in (blocks[0].note or "")


def test_pipes_without_a_divider_are_not_a_table() -> None:
    blocks = compose("Выбор такой: | быстро | или дёшево |")

    assert isinstance(blocks[0], TextBlock)


# --- Диаграммы ---


def test_chart_fence_parses_json() -> None:
    blocks = compose(
        '```chart\n{"kind": "line", "title": "Тренд",'
        ' "series": [{"label": "Q1", "value": 42}], "highlight": "Q1"}\n```',
    )

    assert blocks == [
        ChartBlock(
            kind="line",
            title="Тренд",
            series=[{"label": "Q1", "value": 42}],  # type: ignore[list-item]
            highlight="Q1",
        ),
    ]


def test_chart_title_can_come_from_the_fence() -> None:
    blocks = compose('```chart Сезонность\n{"series": [{"label": "Q1", "value": 1}]}\n```')

    assert blocks[0].title == "Сезонность"
    assert blocks[0].kind == "bar"


def test_broken_chart_json_is_shown_not_dropped() -> None:
    """Модель ошибается в JSON; терять кусок ответа хуже, чем показать его кодом."""
    blocks = compose("```chart\n{сломано}\n```")

    assert isinstance(blocks[0], CodeBlock)
    assert blocks[0].lang == "json"
    assert blocks[0].code == "{сломано}"


def test_chart_with_unknown_kind_falls_back_to_code() -> None:
    blocks = compose('```chart\n{"kind": "pie", "series": []}\n```')

    assert isinstance(blocks[0], CodeBlock)


# --- Цитаты ---


def test_blockquote_becomes_quote_block() -> None:
    blocks = compose("> Сезонность не шум.\n> — Зураб Шахбанов")

    assert blocks == [QuoteBlock(text="Сезонность не шум.", author="Зураб Шахбанов")]


def test_quote_attribution_can_name_the_source_post() -> None:
    blocks = compose("> Сезонность не шум.\n> — Зураб Шахбанов, slug=stl-decomposition")

    assert blocks[0].source == "stl-decomposition"


def test_quote_without_attribution_keeps_the_whole_text() -> None:
    blocks = compose("> Одна строка без подписи.")

    assert blocks[0].text == "Одна строка без подписи."
    assert blocks[0].author is None


def test_lone_dash_line_is_not_mistaken_for_attribution() -> None:
    """Единственная строка цитаты — это текст, даже если начинается с тире."""
    blocks = compose("> — Именно так.")

    assert blocks[0].text == "— Именно так."
    assert blocks[0].author is None


# --- Ответ целиком ---


def test_mixed_answer_keeps_the_order_of_the_source() -> None:
    """Блоки идут ровно в том порядке, в каком их написала модель."""
    blocks = compose(
        "Коротко.\n\n"
        "$$y = T + S$$\n\n"
        "```python\nprint(1)\n```\n\n"
        "| a |\n|---|\n| 1 |\n\n"
        "> Цитата.\n> — Автор\n\n"
        '```chart\n{"series": [{"label": "Q1", "value": 1}]}\n```\n\n'
        "Готово.",
    )

    assert [block.type for block in blocks] == [
        "text",
        "math",
        "code",
        "table",
        "quote",
        "chart",
        "text",
    ]


def test_prose_around_a_block_is_not_glued_together() -> None:
    blocks = compose("До кода.\n```python\nprint(1)\n```\nПосле кода.")

    assert [block.type for block in blocks] == ["text", "code", "text"]
    assert blocks[0].text == "До кода."
    assert blocks[2].text == "После кода."


# --- Недописанный ответ ---


def test_stream_holds_back_the_block_still_being_written() -> None:
    """Последний блок ещё растёт: в него дописывается строка кода."""
    ready, tail = compose_stream("Коротко.\n\n```python\nprint(1)")

    assert [block.type for block in ready] == ["text"]
    assert tail == "```python\nprint(1)"


def test_stream_releases_the_block_once_something_follows_it() -> None:
    ready, tail = compose_stream("Коротко.\n\n```python\nprint(1)\n```\n\nДальше")

    assert [block.type for block in ready] == ["text", "code"]
    assert tail.strip() == "Дальше"


def test_stream_holds_back_a_growing_paragraph() -> None:
    """Абзац может дописаться, поэтому готовым не считается."""
    ready, tail = compose_stream("Первая мысль")

    assert ready == []
    assert tail == "Первая мысль"


def test_stream_holds_back_a_table_still_gaining_rows() -> None:
    ready, tail = compose_stream("Итоги:\n\n| a | b |\n|---|---|\n| 1 | 2 |")

    assert [block.type for block in ready] == ["text"]
    assert tail.startswith("| a | b |")


def test_stream_of_a_finished_answer_matches_compose() -> None:
    """Дописанный ответ разбирается одинаково обоими путями."""
    answer = "Коротко.\n\n```python\nprint(1)\n```\n\n> Цитата.\n> — Автор\n\nВсё."
    ready, tail = compose_stream(answer)

    assert [block.type for block in [*ready, *compose(tail)]] == [
        block.type for block in compose(answer)
    ]


def test_stream_never_loses_text_on_any_prefix() -> None:
    """Готовые блоки плюс разобранный хвост дают ровно то же, что и целиком.

    Инвариант проверяется на каждом префиксе: ответ приходит по токенам, и
    разрыв в любом месте не должен ни терять кусок, ни двоить его.
    """
    answer = "Начало.\n\n$$x^2$$\n\n```sql\nSELECT 1\n```\n\n| a |\n|---|\n| 1 |\n\nКонец"

    for length in range(1, len(answer) + 1):
        prefix = answer[:length]
        ready, tail = compose_stream(prefix)

        assert [b.type for b in [*ready, *compose(tail)]] == [b.type for b in compose(prefix)]


def test_stream_of_empty_answer_is_empty() -> None:
    assert compose_stream("") == ([], "")


# --- Подсветка ---


def test_python_block_carries_highlight_tokens() -> None:
    """Подсветка приходит токенами: фронтенд красит их сам, код остаётся целым."""
    block = compose("```python\ndef f(n):\n    return n\n```")[0]

    assert block.tokens is not None
    assert len(block.tokens) == 2
    assert ("k", "def") in block.tokens[0]


def test_highlight_keeps_the_source_intact() -> None:
    """Из токенов собирается ровно исходный код: копировать и запускать нечего иное."""
    code = "SELECT id, name\nFROM posts\nWHERE id = 1"
    block = compose(f"```sql\n{code}\n```")[0]

    assert block.tokens is not None
    assert "\n".join("".join(text for _, text in line) for line in block.tokens) == code


def test_unknown_language_has_no_tokens() -> None:
    """Подсвечивать нечем — блок всё равно показывается."""
    block = compose("```\nпросто текст\n```")[0]

    assert block.tokens is None
    assert block.code == "просто текст"


def test_highlight_covers_languages_beyond_the_sandbox() -> None:
    """Go не исполняется, но подсвечивается: это разные вещи."""
    block = compose("```go\nfunc main() {}\n```")[0]

    assert block.runnable is False
    assert block.tokens is not None
