"""Заготовки тестов выпуска: образцы файлов, репозиторий, черновики."""

import subprocess
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.draft_models import NewsDraft, NewsDraftLocale
from app.features.news.models import NewsEvent
from app.shared.enums import Locale, NewsDraftState, NewsEventState

NOW = datetime(2026, 9, 15, 12, 0, tzinfo=UTC)

RU = """---
title: "Anthropic выпустила Claude Opus 5"
slug: anthropic-vypustila-opus-5
category: Новости
category_en: News
category_slug: news
lead: "Модель доступна в API с 15 сентября 2026 года."
seo_title: "Anthropic выпустила Claude Opus 5"
seo_description: "Модель доступна в API с 15 сентября 2026 года."
seo_keywords: "anthropic, claude opus 5"
og_title: "Anthropic выпустила Claude Opus 5"
og_description: "Модель доступна в API."
updated: 2026-09-15
---

## Что произошло

15 сентября 2026 года Anthropic выпустила Claude Opus 5.

## Что известно

Контекстное окно — 2 миллиона токенов.

## Источники

- [Анонс Anthropic](https://www.anthropic.com/news/claude-opus-5)
"""

EN = """---
title: "Anthropic releases Claude Opus 5"
slug: anthropic-releases-opus-5
post: anthropic-vypustila-opus-5
locale: en
lead: "The model is available in the API from 15 September 2026."
seo_title: "Anthropic releases Claude Opus 5"
seo_description: "The model is available in the API from 15 September 2026."
seo_keywords: "anthropic, claude opus 5"
og_title: "Anthropic releases Claude Opus 5"
og_description: "The model is available in the API."
updated: 2026-09-15
---

## What happened

Anthropic released Claude Opus 5 on 15 September 2026.

## What we know

The context window is 2 million tokens.

## Sources

- [Anthropic announcement](https://www.anthropic.com/news/claude-opus-5)
"""


def _git(*args: str, cwd: Path) -> str:
    """Git в тесте: синхронно и в одном месте.

    Полный путь к исполняемому файлу не указывается намеренно: git ищется в
    PATH, как и в проверяемом коде, и прописать здесь `/usr/bin/git` значило
    бы проверять не то, что работает в проде.
    """
    done = subprocess.run(  # noqa: S603 — аргументы наши, не пользовательские
        ["git", *args],  # noqa: S607 — git из PATH, как и в проверяемом коде
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def _make_dirs(root: Path) -> None:
    """Каталог материалов без репозитория."""
    (root / "content" / "posts").mkdir(parents=True)


async def _draft(
    session: AsyncSession,
    repo: Path,
    *,
    english: bool = True,
    ru: str = RU,
) -> NewsDraft:
    """Готовый черновик: файлы лежат в базе, а не на диске."""
    del repo
    event = NewsEvent(
        title="Anthropic releases Claude Opus 5",
        topic="llm",
        state=NewsEventState.READY,
        first_seen_at=NOW,
        event_at=NOW,
    )
    session.add(event)
    await session.flush()

    draft = NewsDraft(
        event_id=event.id,
        version=1,
        state=NewsDraftState.READY,
        model="x-ai/grok-4.20",
        prompt_version="test",
    )
    session.add(draft)
    await session.flush()

    session.add(
        NewsDraftLocale(
            draft_id=draft.id,
            locale=Locale.RU,
            title="Anthropic выпустила Claude Opus 5",
            slug="anthropic-vypustila-opus-5",
            lead="Модель доступна в API.",
            body_md="## Что произошло\n\nТекст.",
            file_name="anthropic-vypustila-opus-5.md",
            file_text=ru,
        ),
    )
    if english:
        session.add(
            NewsDraftLocale(
                draft_id=draft.id,
                locale=Locale.EN,
                title="Anthropic releases Claude Opus 5",
                slug="anthropic-releases-opus-5",
                lead="The model is available in the API.",
                body_md="## What happened\n\nText.",
                # Обе версии делят основу имени: материал собирается из
                # соседних файлов, а свой адрес английская держит в `slug`.
                file_name="anthropic-vypustila-opus-5.en.md",
                file_text=EN,
            ),
        )
    await session.flush()
    return draft


async def _again(session: AsyncSession, draft: NewsDraft) -> None:
    """Новый черновик того же события — развитие истории."""
    fresh = NewsDraft(
        event_id=draft.event_id,
        version=draft.version + 1,
        state=NewsDraftState.READY,
        model=draft.model,
        prompt_version=draft.prompt_version,
    )
    session.add(fresh)
    await session.flush()
    stmt = select(NewsDraftLocale).where(NewsDraftLocale.draft_id == draft.id)
    rows = await session.scalars(stmt)
    for row in rows.all():
        session.add(
            NewsDraftLocale(
                draft_id=fresh.id,
                locale=row.locale,
                title=row.title,
                slug=row.slug,
                lead=row.lead,
                body_md=row.body_md,
                file_name=row.file_name,
                file_text=row.file_text,
            ),
        )
    await session.flush()
