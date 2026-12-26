"""Перевод названий разделов в естественный регистр.

**Скрипт, а не миграция, и запускается вручную.** Названия разделов видны
читателю: они стоят в `<title>`, `<h1>`, хлебных крошках, `articleSection` и
OG-карточке. Менять их без подтверждения владельца нельзя, поэтому шаг не
встроен в цепочку Alembic — иначе он применился бы сам на первом же деплое.

Зачем вообще менять. Сейчас в базе лежит `DATA SCIENCE` и `#НОВОСТИ`, то есть
оформление, а не значение. Верхний регистр — задача CSS (`text-transform`), и
он там уже есть: карточки, лента и бегущая строка выводят названия заглавными
независимо от того, что лежит в базе. А вот `<title>` и `articleSection`
отдают ровно то, что в базе, — и поисковик получает крик вместо названия.
Решётка в `#НОВОСТИ` — и вовсе типографика, попавшая в данные.

Запуск после подтверждения:

    python -m app.features.taxonomy.rename_natural_case --apply

Без `--apply` печатает предлагаемые изменения и ничего не пишет.
"""

import asyncio
import sys

from sqlalchemy import select

# Реестр моделей: без него SQLAlchemy не связывает отношения между слайсами.
from app import models as _models  # noqa: F401
from app.core.db import session_factory
from app.core.logging import configure_logging, get_logger
from app.features.posts.md_strategy import CLUSTERS
from app.features.taxonomy.models import Category

log = get_logger(__name__)

# Названия — из списка разделов D-15 (`CLUSTERS`), утверждённого владельцем
# 12.10.2026: у публикации и у этого скрипта одна правда. Слаги не меняются —
# адреса остаются прежними, и переезда не возникает.
PROPOSED: dict[str, tuple[str, str]] = {
    slug: (cluster.name, cluster.name_en) for slug, cluster in CLUSTERS.items()
}


async def rename(*, apply: bool) -> int:
    """Показывает или применяет переименование. Возвращает число изменений."""
    changed = 0
    async with session_factory() as session:
        for category in (await session.scalars(select(Category).order_by(Category.slug))).all():
            proposal = PROPOSED.get(category.slug)
            if proposal is None:
                log.warning("category_without_proposal", slug=category.slug, name=category.name_ru)
                continue
            name_ru, name_en = proposal
            if (category.name_ru, category.name_en) == (name_ru, name_en):
                continue
            log.info(
                "category_rename",
                slug=category.slug,
                was_ru=category.name_ru,
                now_ru=name_ru,
                was_en=category.name_en,
                now_en=name_en,
                applied=apply,
            )
            changed += 1
            if apply:
                category.name_ru = name_ru
                category.name_en = name_en
        if apply:
            await session.commit()
    return changed


def main() -> None:
    """Точка входа. Без `--apply` — сухой прогон."""
    configure_logging()
    apply = "--apply" in sys.argv
    changed = asyncio.run(rename(apply=apply))
    log.info("category_rename_done", changed=changed, applied=apply)
    if not apply:
        log.info("category_rename_hint", hint="повторите с --apply, чтобы записать")


if __name__ == "__main__":
    main()
