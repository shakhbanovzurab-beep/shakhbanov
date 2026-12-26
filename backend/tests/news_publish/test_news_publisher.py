"""Выпуск материала: файл из базы, история, идемпотентность."""

from pathlib import Path

import anyio.to_thread
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.draft_models import NewsDraftLocale, NewsPublication
from app.features.news.publisher import Publisher, PublishError
from app.features.users.models import User
from app.shared.enums import Locale
from tests.news_publish.publish_fakes import EN, RU, _again, _draft, _git, _make_dirs


async def test_the_file_appears_from_the_database(
    session: AsyncSession,
    repo: Path,
    editor: User,
) -> None:
    """Файл пишется на выпуске, и пишется дословно.

    Содержимое не пересобирается из полей: гейты и сверку фактов прошёл
    конкретный текст, и выпускать обязаны его, а не его повторный рендер.
    """
    del editor
    await _draft(session, repo)
    report = await Publisher(session, root=repo).run()

    russian = repo / "content" / "posts" / "anthropic-vypustila-opus-5.md"
    english = repo / "content" / "posts" / "anthropic-vypustila-opus-5.en.md"

    assert report.published == 1
    assert report.failed == 0
    assert russian.read_text(encoding="utf-8") == RU
    assert english.read_text(encoding="utf-8") == EN


async def test_the_material_lands_in_history(
    session: AsyncSession,
    repo: Path,
    editor: User,
) -> None:
    """Материал, о котором сказали миру, обязан существовать в истории."""
    del editor
    await _draft(session, repo)
    await Publisher(session, root=repo).run()

    assert "машина публикует" in _git("log", "--oneline", "-1", cwd=repo)

    stored = await session.scalar(select(NewsPublication))
    assert stored is not None
    assert stored.commit_sha
    assert stored.ru_path == "content/posts/anthropic-vypustila-opus-5.md"
    assert stored.en_path == "content/posts/anthropic-vypustila-opus-5.en.md"


async def test_one_event_gives_one_article(
    session: AsyncSession,
    repo: Path,
    editor: User,
) -> None:
    """Выпущенное не выпускается снова; развитие истории правит ту же статью.

    13 октября выпущенный черновик уходил в выпуск каждые пять минут и лёг
    поверх файла, который исправил человек.
    """
    del editor
    first = await _draft(session, repo)
    await Publisher(session, root=repo).run()

    russian = repo / "content" / "posts" / "anthropic-vypustila-opus-5.md"
    edited = RU.replace("Контекстное окно", "Окно контекста")
    await anyio.to_thread.run_sync(russian.write_text, edited)
    idle = await Publisher(session, root=repo).run()

    assert idle.seen == 0
    assert await anyio.to_thread.run_sync(russian.read_text) == edited

    await anyio.to_thread.run_sync(russian.write_text, RU)
    await _again(session, first)
    second = await Publisher(session, root=repo).run()

    assert (second.published, second.updated) == (0, 1)
    stored = await session.scalar(select(NewsPublication))
    assert stored is not None
    assert stored.revisions == 1


async def test_a_draft_without_a_file_is_refused(
    session: AsyncSession,
    repo: Path,
    editor: User,
) -> None:
    """Файл — источник истины, и без него публиковать нечего."""
    del editor
    draft = await _draft(session, repo)
    for locale in await session.scalars(select(NewsDraftLocale)):
        if locale.locale is Locale.RU:
            locale.file_text = None
    await session.flush()

    report = await Publisher(session, root=repo).run()

    assert report.failed == 1
    assert report.published == 0
    assert draft.failure is not None
    assert "нет файла" in draft.failure


async def test_a_name_with_a_path_is_refused(
    session: AsyncSession,
    repo: Path,
    editor: User,
) -> None:
    """Путь в имени файла — это запись мимо каталога материалов."""
    del editor
    draft = await _draft(session, repo)
    for locale in await session.scalars(select(NewsDraftLocale)):
        if locale.locale is Locale.RU:
            locale.file_name = "../../etc/anthropic-vypustila-opus-5.md"
    await session.flush()

    report = await Publisher(session, root=repo).run()

    assert report.failed == 1
    assert draft.failure is not None
    assert "путём" in draft.failure


async def test_an_english_only_draft_is_refused(
    session: AsyncSession,
    repo: Path,
    editor: User,
) -> None:
    """Адрес материала задаёт русская версия; английская на него ссылается."""
    del editor
    draft = await _draft(session, repo, english=False)
    for locale in await session.scalars(select(NewsDraftLocale)):
        if locale.locale is Locale.RU:
            await session.delete(locale)
    await session.flush()

    report = await Publisher(session, root=repo).run()

    assert report.failed == 1
    assert draft.failure is not None
    assert "русской" in draft.failure


async def test_git_failure_does_not_lose_the_material(
    session: AsyncSession,
    tmp_path: Path,
    editor: User,
) -> None:
    """Репозитория нет — выпуск не состоялся, и это видно."""
    del editor
    await anyio.to_thread.run_sync(_make_dirs, tmp_path)
    draft = await _draft(session, tmp_path)

    report = await Publisher(session, root=tmp_path).run()

    assert report.failed == 1
    assert draft.failure is not None
    assert await session.scalar(select(func.count()).select_from(NewsPublication)) == 0


def test_the_error_type_is_its_own() -> None:
    """Невыпуск — не сбой сети и не отказ модели."""
    assert issubclass(PublishError, Exception)
    assert not issubclass(PublishError, ValueError)
