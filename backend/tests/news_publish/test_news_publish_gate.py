"""Проверка стратегии на выпуске (G-17) и откат файлов при отказе."""

from pathlib import Path

import anyio.to_thread
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.draft_models import NewsPublication
from app.features.news.publisher import Publisher
from app.features.users.models import User
from app.shared.enums import NewsDraftState
from tests.news_publish.publish_fakes import RU, _draft, _git

# Тот же материал без раздела «Источники»: нарушение E-13, которое
# публикация человека отклонила бы.
UNSOURCED = RU.split("## Источники", 1)[0].rstrip() + "\n"


async def test_the_strategy_gate_stops_the_machine_too(
    session: AsyncSession,
    repo: Path,
    editor: User,
) -> None:
    """G-17: машина не публикует того, что не смог бы опубликовать человек."""
    del editor
    draft = await _draft(session, repo, ru=UNSOURCED)

    report = await Publisher(session, root=repo).run()

    assert report.failed == 1
    assert draft.state is NewsDraftState.FAILED
    assert draft.failure is not None
    assert draft.failure.startswith("gate:")
    assert "E-13" in draft.failure
    assert await session.scalar(select(func.count()).select_from(NewsPublication)) == 0
    assert "init" in _git("log", "--oneline", "-1", cwd=repo)


async def test_a_refused_release_leaves_no_files_behind(
    session: AsyncSession,
    repo: Path,
    editor: User,
) -> None:
    """Брошенный незакоммиченный файл остановил бы любую выкатку."""
    del editor
    await _draft(session, repo, ru=UNSOURCED)

    await Publisher(session, root=repo).run()

    assert _git("status", "--porcelain", cwd=repo) == ""


async def test_a_refused_update_restores_the_published_file(
    session: AsyncSession,
    repo: Path,
    editor: User,
) -> None:
    """Отказ правки возвращает прежний текст, а не стирает выпущенное."""
    del editor
    russian = repo / "content" / "posts" / "anthropic-vypustila-opus-5.md"
    await anyio.to_thread.run_sync(russian.write_text, RU)
    await _draft(session, repo, ru=UNSOURCED)

    await Publisher(session, root=repo).run()

    assert await anyio.to_thread.run_sync(russian.read_text) == RU
