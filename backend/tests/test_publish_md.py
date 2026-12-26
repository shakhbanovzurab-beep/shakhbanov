"""Публикация материала из файла: разбор заголовка, проверки и запись в базу."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.posts.md_checks import problems
from app.features.posts.md_files import collect, locale_of, read_front_matter
from app.features.posts.md_publish import publish
from app.features.posts.models import Post, PostSlugHistory
from app.features.seo.models import Redirect
from app.features.taxonomy.models import Category
from app.features.users.models import User
from app.shared.enums import Locale, PostStatus
from app.shared.seo_text import LEAD_MAX
from tests.md_samples import ARTICLE, ENGLISH


def _write(tmp_path: Path, name: str, text: str = ARTICLE) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


async def _publish(session: AsyncSession, path: Path) -> Post:
    post = await publish(session, collect([path])[0])
    await session.commit()
    return post


def test_front_matter_is_parsed(tmp_path: Path) -> None:
    """Поля заголовка разбираются, тело приходит без ведущих пустых строк."""
    meta, body = read_front_matter(_write(tmp_path, "a.md"))

    assert meta["slug"] == "test-material"
    assert meta["category_slug"] == "analytics"
    assert body.startswith("Первый абзац")
    assert body.endswith("\n")


def test_file_without_front_matter_is_rejected(tmp_path: Path) -> None:
    """Файл без заголовка не публикуется: половина полей взялась бы из ниоткуда."""
    path = _write(tmp_path, "b.md", "Просто текст без заголовка.\n")

    with pytest.raises(ValueError, match="front matter"):
        read_front_matter(path)


def test_locale_comes_from_the_file_name(tmp_path: Path) -> None:
    """`имя.en.md` — английская версия, всё остальное — русская."""
    del tmp_path
    assert locale_of(Path("stuff.en.md")) is Locale.EN
    assert locale_of(Path("stuff.md")) is Locale.RU


def test_sibling_language_version_comes_along(tmp_path: Path) -> None:
    """Названный файл тянет за собой вторую версию: публикуются они парой."""
    _write(tmp_path, "pair.md")
    _write(tmp_path, "pair.en.md", ENGLISH)

    material = collect([tmp_path / "pair.md"])[0]

    assert {article.locale for article in material.articles} == {Locale.RU, Locale.EN}
    assert material.identifier == "test-material"


def test_missing_field_is_reported_before_writing(tmp_path: Path) -> None:
    """Отсутствующее поле — отказ, а не страница с пустым описанием в выдаче."""
    text = ARTICLE.replace('seo_description: "Описание для выдачи, короткое и осмысленное."\n', "")
    found = problems(collect([_write(tmp_path, "thin.md", text)])[0])

    assert any("seo_description" in item for item in found)


def test_long_lead_is_rejected(tmp_path: Path) -> None:
    """Лид длиннее предела — отказ: он растягивает первый экран главной."""
    lead = "а" * (LEAD_MAX + 1)
    text = ARTICLE.replace(
        'lead: "Короткое вступление, которое видно в списке материалов."',
        f'lead: "{lead}"',
    )
    found = problems(collect([_write(tmp_path, "wordy.md", text)])[0])

    assert any(f"lead {LEAD_MAX + 1} знаков" in item for item in found)


def test_lead_at_the_limit_passes(tmp_path: Path) -> None:
    """Ровно предел — ещё можно: граница входит в допустимое."""
    text = ARTICLE.replace(
        'lead: "Короткое вступление, которое видно в списке материалов."',
        f'lead: "{"а" * LEAD_MAX}"',
    )
    found = problems(collect([_write(tmp_path, "edge.md", text)])[0])

    assert not any("lead" in item for item in found)


def test_transliterated_english_address_is_rejected(tmp_path: Path) -> None:
    """Английский адрес не бывает транслитерацией русского заголовка (§5.1)."""
    _write(tmp_path, "pair.md")
    text = ENGLISH.replace("slug: a-test-material", "slug: testovyy-material")
    _write(tmp_path, "pair.en.md", text)

    found = problems(collect([tmp_path / "pair.md"])[0])

    assert any("транслитерация" in item for item in found)


def test_english_version_without_link_is_rejected(tmp_path: Path) -> None:
    """Английская версия без поля `post` не привязана ни к чему."""
    _write(tmp_path, "pair.md")
    _write(tmp_path, "pair.en.md", ENGLISH.replace("post: test-material\n", ""))

    found = problems(collect([tmp_path / "pair.md"])[0])

    assert any("не привязана" in item for item in found)


def test_redirect_to_itself_is_rejected(tmp_path: Path) -> None:
    """Правило «сам на себя» — вечный цикл, а не переезд."""
    text = ARTICLE.replace(
        "updated: 2026-09-08",
        "redirect_from:\n  - /blog/test-material\nupdated: 2026-09-08",
    )
    found = problems(collect([_write(tmp_path, "loop.md", text)])[0])

    assert any("совпадает с нынешним адресом" in item for item in found)


async def test_publish_creates_post_and_category(
    session: AsyncSession,
    editor: User,
    tmp_path: Path,
) -> None:
    """Материал заводится опубликованным, а раздел — вместе с ним.

    Раздел проверяется отдельно: API для разделов нет, и если бы команда его
    не заводила, первая статья новой рубрики легла бы без раздела.
    """
    del editor  # Фикстура нужна как редактор в базе, по имени не вызывается.
    post = await _publish(session, _write(tmp_path, "c.md"))

    assert post.slug == "test-material"
    assert post.status is PostStatus.PUBLISHED
    assert post.published_at is not None

    category = (
        await session.execute(select(Category).where(Category.slug == "analytics"))
    ).scalar_one()
    assert post.category_id == category.id
    assert category.name_ru == "Аналитика"


async def test_publish_twice_updates_instead_of_duplicating(
    session: AsyncSession,
    editor: User,
    tmp_path: Path,
) -> None:
    """Повторный запуск правит материал: файл — источник истины, а не заявка."""
    del editor
    path = _write(tmp_path, "d.md")
    await _publish(session, path)

    path.write_text(
        ARTICLE.replace("Тестовый материал", "Он же, переписанный").replace(
            "updated: 2026-09-08",
            "updated: 2026-09-10",
        ),
        encoding="utf-8",
    )
    await _publish(session, path)

    count = (
        await session.execute(
            select(func.count()).select_from(Post).where(Post.slug == "test-material"),
        )
    ).scalar_one()
    assert count == 1


async def test_updated_becomes_the_date_of_the_edit(
    session: AsyncSession,
    editor: User,
    tmp_path: Path,
) -> None:
    """`updated` едет в дату правки: из неё берутся lastmod и dateModified."""
    del editor
    post = await _publish(session, _write(tmp_path, "dated.md"))

    assert post.content_updated_at is not None
    assert post.content_updated_at.date().isoformat() == "2026-09-08"


async def test_changed_text_under_the_old_date_is_refused(
    session: AsyncSession,
    editor: User,
    tmp_path: Path,
) -> None:
    """Текст изменился, а дата осталась прежней — это ложь в `lastmod`."""
    del editor
    path = _write(tmp_path, "stale.md")
    await _publish(session, path)

    path.write_text(
        ARTICLE.replace("Второй абзац.", "Второй абзац, переписанный.").replace(
            "updated: 2026-09-08",
            "updated: 2026-09-01",
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="старше записанной"):
        await publish(session, collect([path])[0])


async def test_english_version_joins_the_same_post(
    session: AsyncSession,
    editor: User,
    tmp_path: Path,
) -> None:
    """Английский файл добавляет версию к материалу, а не заводит второй."""
    del editor
    await _publish(session, _write(tmp_path, "pair.md"))
    post = await _publish(session, _write(tmp_path, "pair.en.md", ENGLISH))

    assert post.slug == "test-material"
    assert {item.locale for item in post.translations} == {Locale.RU, Locale.EN}
    english = post.translation(Locale.EN)
    assert english is not None
    assert english.slug == "a-test-material"

    count = (await session.execute(select(func.count()).select_from(Post))).scalar_one()
    assert count == 1


async def test_orphan_english_version_is_refused(
    session: AsyncSession,
    editor: User,
    tmp_path: Path,
) -> None:
    """Английская версия в одиночку не заводит материал: адрес достался бы русский."""
    del editor
    path = _write(tmp_path, "alone.en.md", ENGLISH)

    with pytest.raises(ValueError, match="сначала публикуется русская версия"):
        await publish(session, collect([path])[0])


async def test_republishing_russian_keeps_the_english_version(
    session: AsyncSession,
    editor: User,
    tmp_path: Path,
) -> None:
    """Правка одной версии не сносит вторую — даже если её файла нет рядом."""
    del editor
    russian = _write(tmp_path, "pair.md")
    await _publish(session, russian)
    await _publish(session, _write(tmp_path, "pair.en.md", ENGLISH))

    (tmp_path / "pair.en.md").unlink()
    russian.write_text(
        ARTICLE.replace("Второй абзац.", "Второй абзац, переписанный.").replace(
            "updated: 2026-09-08",
            "updated: 2026-09-12",
        ),
        encoding="utf-8",
    )
    post = await _publish(session, russian)

    assert {item.locale for item in post.translations} == {Locale.RU, Locale.EN}


async def test_redirect_from_becomes_a_rule(
    session: AsyncSession,
    editor: User,
    tmp_path: Path,
) -> None:
    """Прежний адрес старой платформы отдаёт 301 на нынешний."""
    del editor
    text = ARTICLE.replace(
        "updated: 2026-09-08",
        "redirect_from:\n  - /staryy-adres-materiala/\nupdated: 2026-09-08",
    )
    await _publish(session, _write(tmp_path, "moved.md", text))

    rule = (
        await session.execute(
            select(Redirect).where(Redirect.old_path == "/staryy-adres-materiala"),
        )
    ).scalar_one()
    assert rule.new_path == "/blog/test-material"
    assert rule.status == 301


async def test_renamed_article_is_found_through_its_history(
    session: AsyncSession,
    editor: User,
    tmp_path: Path,
) -> None:
    """Переезд правит ту же статью: прежний адрес остаётся в истории.

    Без этого переименование заводило бы вторую статью, и на сайте оказались
    бы обе — старая по прежнему адресу и новая по нынешнему.
    """
    del editor
    path = _write(tmp_path, "renamed.md")
    first = await _publish(session, path)

    path.write_text(
        ARTICLE.replace("slug: test-material", "slug: test-material-renamed").replace(
            "updated: 2026-09-08",
            "redirect_from:\n  - /blog/test-material\nupdated: 2026-09-08",
        ),
        encoding="utf-8",
    )
    second = await _publish(session, path)

    assert second.id == first.id
    assert second.slug == "test-material-renamed"
    history = (
        (
            await session.execute(
                select(PostSlugHistory.slug).where(PostSlugHistory.post_id == first.id),
            )
        )
        .scalars()
        .all()
    )
    assert "test-material" in history


async def test_future_date_is_refused(tmp_path: Path) -> None:
    """Дата правки из будущего — опечатка, а не публикация наперёд."""
    tomorrow = datetime.now(UTC).date().replace(year=datetime.now(UTC).year + 1)
    text = ARTICLE.replace("updated: 2026-09-08", f"updated: {tomorrow.isoformat()}")
    found = problems(collect([_write(tmp_path, "future.md", text)])[0])

    assert any("из будущего" in item for item in found)
