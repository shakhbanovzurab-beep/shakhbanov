"""Опровержение материала (N-02): из файла — в базу — на страницу.

Статья с ошибкой не удаляется: она получает блок над текстом и `correction`
в разметке. Здесь проверяется путь данных до страницы; блок и разметку
проверяет фронтенд.
"""

from datetime import date
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.posts.md_checks import problems
from app.features.posts.md_files import collect
from app.features.posts.md_publish import publish
from app.features.posts.service import PostService
from app.features.users.models import User
from app.shared.enums import Locale
from tests.md_samples import ARTICLE

CORRECTION = """correction:
  date: 2026-09-08
  wrong: "Модель доступна всем пользователям."
  right: "Модель доступна только в API для корпоративных клиентов."
"""


def _with(text: str, block: str = CORRECTION) -> str:
    """Тот же материал с полем `correction` в заголовке."""
    return text.replace("updated: 2026-09-08\n", f"updated: 2026-09-08\n{block}", 1)


def _file(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "material.md"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_complete_correction_passes(tmp_path: Path) -> None:
    found = problems(collect([_file(tmp_path, _with(ARTICLE))])[0])
    assert not [item for item in found if "N-02" in item]


def test_a_correction_needs_all_three_parts(tmp_path: Path) -> None:
    """Блок без «что верно» сообщает об ошибке, но не исправляет её."""
    block = 'correction:\n  date: 2026-09-08\n  wrong: "Неверно."\n'
    found = problems(collect([_file(tmp_path, _with(ARTICLE, block))])[0])
    assert any("[N-02]" in item for item in found)


def test_a_correction_moves_the_date_of_the_edit(tmp_path: Path) -> None:
    """Опровержение — правка текста: `updated` не может быть раньше него (C-23)."""
    later = CORRECTION.replace("2026-09-08", "2026-09-20")
    found = problems(collect([_file(tmp_path, _with(ARTICLE, later))])[0])
    assert any("updated раньше даты опровержения" in item for item in found)


async def test_the_page_receives_the_correction(
    session: AsyncSession,
    editor: User,
    tmp_path: Path,
) -> None:
    del editor
    await publish(session, collect([_file(tmp_path, _with(ARTICLE))])[0])
    await session.commit()

    detail = await PostService(session).get_detail("test-material", Locale.RU)

    assert detail.correction is not None
    assert detail.correction.on == date(2026, 9, 8)
    assert detail.correction.right.startswith("Модель доступна только в API")


async def test_a_page_without_a_correction_has_none(
    session: AsyncSession,
    editor: User,
    tmp_path: Path,
) -> None:
    del editor
    await publish(session, collect([_file(tmp_path, ARTICLE)])[0])
    await session.commit()

    detail = await PostService(session).get_detail("test-material", Locale.RU)

    assert detail.correction is None
