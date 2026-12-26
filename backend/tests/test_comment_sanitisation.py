"""Безопасность рендеринга пользовательского Markdown."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.comments.schemas import CommentCreate
from app.features.comments.service import CommentService
from app.models import User
from app.shared.content import parse_markdown, render_user_markdown
from app.shared.enums import Locale
from tests.conftest import make_post

XSS_PAYLOADS = [
    "<script>alert(1)</script>",
    "<img src=x onerror=alert(1)>",
    "<svg/onload=alert(1)>",
    "<iframe src=javascript:alert(1)></iframe>",
    '<a href="javascript:alert(1)">клик</a>',
    "<body onload=alert(1)>",
    '<div style="background:url(javascript:alert(1))">текст</div>',
    "<object data=javascript:alert(1)></object>",
]


# Проверяем отсутствие исполняемых тегов, а не подстрок: экранированный
# текст «&lt;img onerror=…&gt;» безвреден, хотя подстроку и содержит.
DANGEROUS_TAGS = ("<script", "<iframe", "<img", "<svg", "<object", "<body", "<embed")


@pytest.mark.parametrize("payload", XSS_PAYLOADS)
def test_raw_html_never_becomes_an_element(payload: str) -> None:
    html = render_user_markdown(payload).lower()

    for tag in DANGEROUS_TAGS:
        assert tag not in html
    assert "onerror=alert" not in html.replace("&lt;", "<").split("<p>")[0]
    assert "&lt;" in html or "<p>" in html


@pytest.mark.parametrize("payload", XSS_PAYLOADS)
def test_no_event_handler_attributes_survive(payload: str) -> None:
    """Обработчики событий могут остаться только внутри экранированного текста."""
    html = render_user_markdown(payload)

    assert 'onerror="' not in html
    assert "onerror=" not in html.replace("&lt;", "").replace("&gt;", "") or "&lt;" in html


def test_javascript_url_is_not_turned_into_a_link() -> None:
    html = render_user_markdown("[клик](javascript:alert(1))")

    assert "<a " not in html
    assert 'href="javascript:' not in html


def test_formatting_still_works() -> None:
    html = render_user_markdown("**жирный**, *курсив* и `код`")

    assert "<strong>жирный</strong>" in html
    assert "<em>курсив</em>" in html
    assert "<code>код</code>" in html


@pytest.mark.parametrize(
    ("markdown", "expected"),
    [
        ("# Спасибо!", "<h2>Спасибо!</h2>"),
        ("## Раздел", "<h3>Раздел</h3>"),
        ("### Мелкий", "<h4>Мелкий</h4>"),
    ],
)
def test_headings_render_one_level_below_the_page(markdown: str, expected: str) -> None:
    """Редактор предлагает заголовки, и разбор обязан их понимать.

    Без правила `heading` «# Спасибо!» уходило абзацем с решёткой. Уровень
    опущен на ступень: у страницы обсуждения свой `<h1>`, второго ей не нужно.
    """
    html = render_user_markdown(markdown)

    assert html.strip() == expected


def test_hash_without_space_stays_text() -> None:
    """«#тег» — не заголовок: решётка без пробела остаётся текстом."""
    assert render_user_markdown("#тег").strip() == "<p>#тег</p>"


def test_code_fence_is_preserved() -> None:
    html = render_user_markdown("```python\nx = 1\n```")

    assert "<pre><code" in html
    assert "x = 1" in html


def test_external_links_get_protective_rel() -> None:
    html = render_user_markdown("[сайт](https://example.com)")

    assert 'rel="nofollow noopener noreferrer"' in html
    assert 'target="_blank"' in html


def test_author_content_may_contain_html() -> None:
    """Текст материала пишет редакция: сырой HTML в нём допустим."""
    html = parse_markdown('<figure class="wide">картинка</figure>', Locale.RU).html

    assert "<figure" in html


async def test_stored_comment_html_is_safe(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="xss", title_ru="Проверка")

    comment = await CommentService(session).create(
        post.id,
        CommentCreate(
            body_md="Привет <script>alert(1)</script> и <img src=x onerror=alert(1)>",
        ),
        author,
    )

    lowered = comment.body_html.lower()
    assert "<script" not in lowered
    assert "<img" not in lowered
    assert "&lt;script&gt;" in comment.body_html
