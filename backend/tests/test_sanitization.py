"""Очистка разметки: тело материала и текст комментария.

Тело статьи собиралось пресетом `commonmark`, у которого `html=True`, и
уходило на фронтенд прямо в `dangerouslySetInnerHTML`. `<script>` через
innerHTML не исполняется — а `<img onerror>`, `<svg onload>` и `<iframe
srcdoc>` исполняются: автор, то есть роль с наименьшим доверием в редакции,
получал постоянное выполнение кода в браузере каждого читателя и каждого
администратора.

Список разрешённого закрытый: проверяется и то, что вырезано опасное, и то,
что уцелела вся редакционная вёрстка. Второе важно не меньше первого —
очиститель, ломающий формулы и подсветку кода, снимут при первой же жалобе.
"""

import re

import pytest

from app.shared.content import parse_markdown, render_user_markdown, sanitize_article_html
from app.shared.enums import Locale

# Обработчик события внутри настоящего тега. Экранированный текст под шаблон не
# попадает: у него нет открывающей угловой скобки, а значит нет и тега.
EVENT_HANDLER = re.compile(r"<[a-zA-Z][^>]*\son[a-z]+\s*=", re.IGNORECASE)
# Живой тег с исполняемым содержимым.
EXECUTABLE_TAG = re.compile(r"<\s*(script|iframe|object|embed|style|link|form)\b", re.IGNORECASE)
# Исполняемая схема в настоящем атрибуте.
EXECUTABLE_URL = re.compile(
    r"<[a-zA-Z][^>]*=\s*[\"\']?\s*(javascript|vbscript|data):",
    re.IGNORECASE,
)


def assert_inert(html: str) -> None:
    """Разметка ничего не исполняет: ни обработчиков, ни исполняемых схем."""
    assert not EVENT_HANDLER.search(html), f"обработчик события уцелел: {html!r}"
    assert not EXECUTABLE_TAG.search(html), f"исполняемый тег уцелел: {html!r}"
    assert not EXECUTABLE_URL.search(html), f"исполняемая схема уцелела: {html!r}"

# --- Что должно быть вырезано ---

ATTACKS = [
    '<img src=x onerror="alert(1)">',
    '<svg onload="alert(1)"></svg>',
    '<iframe srcdoc="&lt;script&gt;alert(1)&lt;/script&gt;"></iframe>',
    "<script>alert(1)</script>",
    '<body onload="alert(1)">',
    '<a href="javascript:alert(1)">клик</a>',
    '<a href="vbscript:alert(1)">клик</a>',
    '<form action="https://evil.example"><input name="p"></form>',
    '<object data="https://evil.example/x.swf"></object>',
    '<embed src="https://evil.example/x.swf">',
    '<link rel="stylesheet" href="https://evil.example/x.css">',
    '<style>body{background:url("javascript:alert(1)")}</style>',
    "<math><mtext><style><img src=x onerror=alert(1)></style></mtext></math>",
    '<div onmouseover="alert(1)">наведи</div>',
    '<input autofocus onfocus="alert(1)">',
]


@pytest.mark.parametrize("payload", ATTACKS)
def test_article_sanitizer_removes_execution(payload: str) -> None:
    """Ни один обработчик события и ни одна исполняемая схема не переживают очистку."""
    assert_inert(sanitize_article_html(payload))


def test_attack_in_markdown_body_never_reaches_html() -> None:
    """Полный путь: Markdown материала → HTML страницы."""
    parsed = parse_markdown('Текст <img src=x onerror="alert(1)"> и <script>alert(2)</script>.', Locale.RU)

    assert_inert(parsed.html)


# --- Что обязано уцелеть ---


def test_editorial_markup_survives() -> None:
    """Вёрстка материала не должна пострадать от очистки."""
    markdown = (
        "# Заголовок\n\n"
        "Абзац со **сильным**, *наклонным* и `кодом`, ссылка на "
        "[сайт](https://example.com).\n\n"
        "## Раздел\n\n"
        "| Колонка | Значение |\n|---|---|\n| a | 1 |\n\n"
        "```python\ndef f() -> int:\n    return 1\n```\n\n"
        "$$E = mc^2$$\n\n"
        '::: widget gradient-descent {"lr": 0.1}\n:::\n\n'
        "![Картинка](https://cdn.shakhbanov.org/a.png)\n"
    )

    html = parse_markdown(markdown, Locale.RU).html

    assert "<h1>" in html
    assert "<strong>" in html
    assert "<em>" in html
    assert "<table>" in html
    assert 'class="codeblk"' in html, "подсветка Pygments вырезана"
    assert 'class="cl"' in html, "разметка строк кода вырезана"
    assert 'class="math' in html, "формула для KaTeX вырезана"
    assert 'data-widget="gradient-descent"' in html, "якорь виджета вырезан"
    assert 'src="https://cdn.shakhbanov.org/a.png"' in html
    assert 'href="https://example.com"' in html


def test_widget_props_survive_as_data_attribute() -> None:
    """Параметры виджета читает React: они обязаны доехать до разметки."""
    html = parse_markdown('::: widget chart {"kind": "line"}\n:::\n', Locale.RU).html

    assert "data-props" in html
    assert "line" in html


# --- Комментарии ---


def test_comment_html_is_escaped_by_the_parser() -> None:
    """Сырой HTML в комментарии остаётся текстом."""
    html = render_user_markdown("Привет <img src=x onerror=alert(1)> и <b>жирный</b>")

    assert_inert(html)
    # Текст остаётся текстом: читатель видит то, что написал, а не пустоту.
    assert "&lt;img" in html


@pytest.mark.parametrize("payload", ATTACKS)
def test_comment_sanitizer_is_a_second_line(payload: str) -> None:
    """Вторая линия защиты работает на сервере, а не только в браузере.

    В коде она была объявлена клиентским очистителем — но DOMPurify без DOM
    отключается и возвращает вход как есть: в серверной отрисовке, то есть в
    самом HTML документа, второго рубежа не существовало вовсе.
    """
    assert_inert(render_user_markdown(payload))


def test_external_links_in_comments_are_marked() -> None:
    """Внешняя ссылка не передаёт вес и не открывает доступ к window.opener."""
    html = render_user_markdown("[ссылка](https://evil.example)")

    assert 'rel="nofollow noopener noreferrer"' in html
    assert 'target="_blank"' in html


def test_comment_keeps_its_own_formatting() -> None:
    """Разрешённое форматирование комментария уцелевает."""
    html = render_user_markdown("**жирный** и `код`\n\n- пункт\n- второй")

    assert "<strong>" in html
    assert "<code>" in html
    assert "<li>" in html
