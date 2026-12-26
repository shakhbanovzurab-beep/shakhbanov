"""Языковая изоляция: ссылки ответа и переходы ведут только в версию читателя.

Слаг и маршрут называет модель, и знать, что у английской версии свой
префикс и свои слаги, она не обязана. Поэтому каждая внутренняя ссылка
сверяется с каталогом: материал версии читателя получает её адрес, материал
без неё теряет ссылку, но не текст.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.commands import NavigateCommand, OpenArticleCommand
from app.features.leo.links import localized_route, own_links, rewrite, route_locale
from app.features.leo.navigation import build_client_tools
from app.features.leo.tools import ToolResult
from app.features.posts.models import Post
from app.shared.enums import Locale


def test_route_belongs_to_its_version() -> None:
    assert route_locale("/en") == Locale.EN
    assert route_locale("/en/blog/what-is-a-vector") == Locale.EN
    assert route_locale("/blog/ponyatie-vektora") == Locale.RU
    assert route_locale("/entropy") == Locale.RU


def test_routes_are_moved_into_the_reader_version() -> None:
    assert localized_route("/lab", Locale.EN) == "/en/lab"
    assert localized_route("/en/lab", Locale.RU) == "/lab"
    assert localized_route("/", Locale.EN) == "/en"
    assert localized_route("/en", Locale.RU) == "/"
    assert localized_route("/en/lab", Locale.EN) == "/en/lab"


def test_links_are_rewritten_by_the_resolved_slugs() -> None:
    resolved: dict[str, str | None] = {"ponyatie-vektora": "what-is-a-vector", "lebon": None}
    text = (
        "Read [the vector post](/blog/ponyatie-vektora) and [Le Bon](/blog/lebon). "
        "Also https://shakhbanov.org/blog/ponyatie-vektora#basis and the [lab](/lab).\n"
        "> Crowds never thirsted after truth.\n> — Gustave Le Bon, slug=lebon"
    )

    out = rewrite(text, resolved, Locale.EN)

    assert "[the vector post](/en/blog/what-is-a-vector)" in out
    assert "and Le Bon." in out
    assert "https://shakhbanov.org/en/blog/what-is-a-vector#basis" in out
    assert "[lab](/en/lab)" in out
    assert "slug=" not in out
    assert "— Gustave Le Bon" in out
    assert "lebon" not in out.replace("Le Bon", "")


def test_external_links_are_left_alone() -> None:
    text = "See [the docs](https://pandas.pydata.org/docs/blog/x) and /var/log/blog/x."

    assert rewrite(text, {"x": None}, Locale.EN) == text


async def test_answer_links_follow_the_catalogue(
    session: AsyncSession,
    bilingual: Post,
    russian_only: Post,
) -> None:
    """Английскому читателю — адрес английской версии; русской статьи — нет."""
    answer = (
        "Start with [vectors](/blog/ponyatie-vektora), then [the crowd]"
        "(/en/blog/lebon-psihologiya-narodov-i-mass).\n> Quote.\n> — Author, slug=ponyatie-vektora"
    )

    english = await own_links(session, answer, Locale.EN)
    russian = await own_links(
        session, "Смотрите [вектор](/en/blog/ponyatie-vektora-en).", Locale.RU
    )

    assert "[vectors](/en/blog/ponyatie-vektora-en)" in english
    assert "then the crowd." in english
    assert "lebon-psihologiya" not in english
    assert "slug=ponyatie-vektora-en" in english
    assert russian == "Смотрите [вектор](/blog/ponyatie-vektora)."


async def test_open_article_is_vetted_like_read_article(
    session: AsyncSession,
    bilingual: Post,
    russian_only: Post,
) -> None:
    """Открыть можно только материал версии читателя — и под его адресом."""
    tool = build_client_tools(Locale.EN)["open_article"]

    swapped = await tool.vet(session, {"slug": "ponyatie-vektora"})
    refused = await tool.vet(session, {"slug": "lebon-psihologiya-narodov-i-mass"})

    assert isinstance(swapped, dict)
    assert tool.build(None, swapped) == OpenArticleCommand(slug="ponyatie-vektora-en")
    assert isinstance(refused, ToolResult)
    assert "was not found" in refused.content


async def test_navigation_stays_inside_the_reader_version(
    session: AsyncSession,
    bilingual: Post,
    russian_only: Post,
) -> None:
    tool = build_client_tools(Locale.EN)["navigate"]

    lab = await tool.vet(session, {"route": "/lab"})
    post = await tool.vet(session, {"route": "/blog/ponyatie-vektora"})
    foreign = await tool.vet(session, {"route": "/blog/lebon-psihologiya-narodov-i-mass"})

    assert isinstance(lab, dict)
    assert isinstance(post, dict)
    assert tool.build(None, lab) == NavigateCommand(route="/en/lab")
    assert tool.build(None, post) == NavigateCommand(route="/en/blog/ponyatie-vektora-en")
    assert isinstance(foreign, ToolResult)
    # Даже без сверки команда не уводит на маршрут другой версии.
    assert build_client_tools(Locale.RU)["navigate"].build(None, {"route": "/en/lab"}) == (
        NavigateCommand(route="/lab")
    )
