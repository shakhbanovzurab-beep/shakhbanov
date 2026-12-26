"""Карта переезда со старой платформы.

Переезд — единственная часть SEO, у которой нет второго шанса: адрес, который
в день переключения ответил 404, поисковик выкидывает из индекса вместе с
накопленным весом, и вернуть его переносом файла уже нельзя.
"""

from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.seo.models import Redirect
from app.features.seo.redirect_import import _chains, _rules
from app.features.seo.redirects import all_rules, normalize_path, resolve


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("/about-me/", "/about-me"),
        ("/about-me", "/about-me"),
        ("/", "/"),
        ("//", "/"),
        ("/a/b///", "/a/b"),
        ("about-me", "/about-me"),
        ("/about-me/?utm_source=x", "/about-me"),
        ("/about-me#anchor", "/about-me"),
    ],
)
def test_path_normalisation(raw: str, expected: str) -> None:
    """Обе формы старого адреса приводятся к одной ещё до поиска правила.

    Без этого `/about-me/` получал бы сперва 308 на форму без слэша и только
    потом 301 на новый адрес — цепочка, запрещённая стандартом проекта.
    """
    assert normalize_path(raw) == expected


async def test_rule_matches_both_slash_forms(session: AsyncSession) -> None:
    """Правило срабатывает и на адресе со слэшем, и на адресе без него."""
    session.add(Redirect(old_path="/gradientnyy-spusk", new_path="/blog/gradientnyy-spusk"))
    await session.flush()

    for form in ("/gradientnyy-spusk", "/gradientnyy-spusk/", "/gradientnyy-spusk/?utm_source=vk"):
        rule = await resolve(session, form)
        assert rule is not None, form
        assert rule.new_path == "/blog/gradientnyy-spusk"
        assert rule.status == 301


async def test_absent_path_has_no_rule(session: AsyncSession) -> None:
    """Адрес без правила остаётся 404, а не превращается в догадку."""
    assert await resolve(session, "/never-existed") is None


async def test_gone_rule_carries_no_target(session: AsyncSession) -> None:
    """Там, где эквивалента нет, правило хранит 410 и пустую цель."""
    session.add(Redirect(old_path="/2fa", new_path=None, status=410, reason="нет эквивалента"))
    await session.flush()

    rule = await resolve(session, "/2fa/")
    assert rule is not None
    assert rule.status == 410
    assert rule.new_path is None


async def test_overlong_path_is_not_queried(session: AsyncSession) -> None:
    """Путь длиннее столбца не мог быть записан — и не идёт в базу запросом."""
    assert await resolve(session, "/" + "x" * 600) is None


async def test_map_is_served_to_the_proxy(session: AsyncSession, client: AsyncClient) -> None:
    """Прокси получает карту целиком: она живёт у него в памяти."""
    session.add(Redirect(old_path="/old", new_path="/blog/new"))
    await session.flush()

    response = await client.get("/redirects")

    assert response.status_code == 200
    assert response.json() == [{"old_path": "/old", "new_path": "/blog/new", "status": 301}]


async def test_map_survives_head(client: AsyncClient) -> None:
    """Карта переезда — машинный формат: HEAD по ней обязан отвечать."""
    assert (await client.head("/redirects")).status_code == 200


async def test_empty_map_is_valid(session: AsyncSession) -> None:
    """До решений владельца карта пуста — и это рабочее состояние, не ошибка."""
    assert await all_rules(session) == []


def test_import_keeps_undecided_rows_out() -> None:
    """UNKNOWN не превращается в правило: цель за владельца не придумывается."""
    rules, report = _rules(
        [
            {"old_url": "https://shakhbanov.org/a/", "proposed_new_url": "/blog/a",
             "status": "MIGRATED", "reason": ""},
            {"old_url": "https://shakhbanov.org/b/", "proposed_new_url": "",
             "status": "UNKNOWN", "reason": "OWNER DECISION"},
            {"old_url": "https://shakhbanov.org/c/", "proposed_new_url": "",
             "status": "GONE", "reason": "нет эквивалента"},
            {"old_url": "https://shakhbanov.org/", "proposed_new_url": "https://shakhbanov.org/",
             "status": "UNCHANGED", "reason": ""},
        ],
    )

    assert [(rule.old_path, rule.new_path, rule.status) for rule in rules] == [
        ("/a", "/blog/a", 301),
        ("/c", None, 410),
    ]
    assert report.undecided == 1
    # Главная не переезжает: правило «сам на себя» — вечный цикл, а не редирект.
    assert report.skipped_same == 1


def test_import_rejects_decided_row_without_target() -> None:
    """MIGRATED без нового адреса — ошибка файла, а не молчаливый пропуск."""
    _, report = _rules(
        [{"old_url": "/a/", "proposed_new_url": "", "status": "MIGRATED", "reason": ""}],
    )
    assert report.rejected


def test_import_refuses_chains() -> None:
    """`A → B → C` не доходит до базы: цепочка ловится до записи."""
    rules, _ = _rules(
        [
            {"old_url": "/a/", "proposed_new_url": "/b", "status": "MIGRATED", "reason": ""},
            {"old_url": "/b/", "proposed_new_url": "/c", "status": "MIGRATED", "reason": ""},
        ],
    )
    assert _chains(rules)


def test_inventory_file_parses() -> None:
    """Реальный файл инвентаря читается тем же кодом, что и в день переключения.

    Тест намеренно ходит в файл репозитория: карта переезда, которая не
    разбирается, обнаружится тогда, когда старого сайта уже нет.
    """
    root = Path(__file__).resolve().parents[2]
    source = root / "docs" / "seo" / "inventory" / "redirect-map-TEMPLATE.csv"
    if not source.exists():  # pragma: no cover — файл может уехать в другой отчёт
        pytest.skip("инвентарь не найден")

    import csv  # noqa: PLC0415 — нужен только здесь

    with source.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    rules, report = _rules(rows)
    assert report.total == 140, "инвентарь изменился — пересобери его до переключения"
    assert not report.rejected
    assert not _chains(rules)
    # Столько позиций ждут решения владельца. Число входит в отчёт о миграции.
    assert report.undecided == 134
