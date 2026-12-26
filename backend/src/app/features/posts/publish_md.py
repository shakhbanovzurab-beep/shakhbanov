"""Публикация материала из файла — единственный способ завести статью.

Статья пишется файлом и живёт в репозитории, а на сайт до этой команды
попадала руками через админку. Для одной статьи это терпимо, для рубрики —
нет: форма заполняется десятью полями на языковую версию, каждая сессия
заполняет их чуть иначе, и расхождение файла с сайтом замечается через
неделю. Поэтому публикация одна на всех, а файл — источник истины:

    python -m app.features.posts.publish_md content/posts/rfm-analiz.md
    python -m app.features.posts.publish_md --all
    python -m app.features.posts.publish_md --check --all

Команда не обходит ничего из того, что делает админка: материал заводится тем
же `PostEditor`, что и эндпоинт, с той же проверкой прав редактора, тем же
выводом HTML, оглавления и счётчиков из текста и той же рассылкой факта
публикации в IndexNow, кэш фронтенда и поисковый индекс. Отличается только
источник полей — front matter файла вместо тела запроса. Turnstile здесь ни
при чём: он подтверждает, что за браузером человек, а не даёт право
публиковать.

Сверх переноса полей команда делает четыре вещи, каждая из которых прежде
оставалась на память публикующего:

* **Языковые версии публикуются парой.** `имя.md` и `имя.en.md` — один
  материал; названный файл тянет за собой соседний. Порознь нельзя: набор
  переводов в правке заменяется целиком, и публикация одной русской версии
  снесла бы английскую.
* **Заголовок проверяется до записи.** Нет обязательного поля, английский
  адрес оказался транслитерацией русского заголовка, дата правки старше уже
  записанной — это отказ, а не запись в логе после того, как материал уехал
  на сайт.
* **`redirect_from` становится картой переезда.** Прежний адрес отдаёт 301 на
  нынешний — один прыжок, без цепочек.
* **`updated` — дата содержательной правки.** Из неё берутся `lastmod` карты
  сайта и `dateModified` разметки, поэтому она приходит из файла, а не из
  момента запуска: перезапуск на неизменённом тексте не вправе объявлять
  статью свежей.

Повторный запуск обновляет материал, а не заводит второй: опознаватель
ищется в базе вместе с историей адресов, и найденный материал правится.
"""

import argparse
import asyncio
import sys
from pathlib import Path

# Реестр моделей: без него SQLAlchemy не связывает отношения между слайсами.
from app import models as _models  # noqa: F401
from app.core.logging import configure_logging, get_logger
from app.features.posts.md_checks import advice, collisions, problems
from app.features.posts.md_files import DEFAULT_CONTENT_DIR, collect, sift
from app.features.posts.md_publish import run

log = get_logger(__name__)


def _arguments(argv: list[str]) -> argparse.Namespace:
    """Разбирает аргументы команды."""
    parser = argparse.ArgumentParser(
        prog="publish_md",
        description="Публикация материалов блога из файлов Markdown",
    )
    parser.add_argument("paths", nargs="*", type=Path, help="файлы материалов")
    parser.add_argument(
        "--all",
        action="store_true",
        help=f"взять все материалы каталога (по умолчанию {DEFAULT_CONTENT_DIR})",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="только проверить заголовки и тексты, ничего не записывая",
    )
    return parser.parse_args(argv)


def _paths(args: argparse.Namespace) -> list[Path]:
    """Файлы, которые нужно опубликовать."""
    paths: list[Path] = list(args.paths)
    if not args.all:
        return paths
    roots = [path for path in paths if path.is_dir()] or [DEFAULT_CONTENT_DIR]
    files = [path for path in paths if not path.is_dir()]
    for root in roots:
        files += sorted(root.glob("*.md"))
    return files


def main() -> None:
    """Точка входа команды."""
    configure_logging()
    args = _arguments(sys.argv[1:])
    paths = _paths(args)
    if not paths:
        sys.exit("укажите файлы материалов или --all")

    materials, skipped = sift(paths) if args.all else (collect(paths), [])
    for line in skipped:
        sys.stdout.write(f"  · пропущен черновик: {line}\n")
    for line in [item for material in materials for item in advice(material)]:
        sys.stdout.write(f"  ! {line}\n")
    trouble = [item for material in materials for item in problems(material)]
    trouble += collisions(materials)
    if trouble:
        sys.exit("\n".join(trouble))

    if args.check:
        sys.stdout.write(f"Проверено материалов: {len(materials)}\n")
        return
    asyncio.run(run(materials))


if __name__ == "__main__":
    main()
