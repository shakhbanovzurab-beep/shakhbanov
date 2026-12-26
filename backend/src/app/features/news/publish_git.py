"""Работа выпуска с файлами и историей: git, откат файлов, проверка материала.

Отдельно от `publisher.py`, потому что это другая ответственность: выпуск
решает, что и когда выходит, а здесь — как файл попадает в историю и что
делать, если не попал. Своя обёртка над git, а не библиотека: нужны три
команды, и тянуть ради них зависимость значит взять на себя её обновления.
"""

import asyncio
from pathlib import Path
from typing import Final

from app.core.config import settings
from app.features.posts.md_checks import problems
from app.features.posts.md_files import Material

#: Сколько ждём git. Команда локальная и быстрая; зависшая означает, что
#: репозиторий заблокирован чужой операцией, и ждать её незачем.
GIT_TIMEOUT: Final = 30.0


class PublishError(Exception):
    """Материал не выпущен. Причина в тексте."""


class GateError(PublishError):
    """Материал не прошёл проверки публикации — тот же текст не пройдёт и завтра.

    Отдельный вид отказа, потому что у него другая судьба: сбой git или базы
    повторяют следующим ходом, а нарушение стратегии в тексте повтор не
    исправит, и черновик закрывается, а не крутится каждые пять минут.
    """


def gate(material: Material) -> None:
    """Те же проверки, что у `publish_md`: поля, тело, ссылки, стратегия (G-17).

    Человек публикует через `publish_md`, и там материал проверяется до
    записи. Выпуск машины зовёт публикацию напрямую и до 12 октября проверку
    обходил: нарушение C-01 или E-13 в тексте модели вышло бы на сайт без
    отказа. Проверка общая, а не своя копия, — иначе машина опубликовала бы
    то, что человек не смог бы.
    """
    found = problems(material)
    if found:
        raise GateError("; ".join(found))


def _identity(cwd: Path) -> list[str]:
    """Настройки git, которые нельзя брать из окружения контейнера.

    Подпись задаётся явно: у одноразового контейнера нет ни `~/.gitconfig`, ни
    личности, а `git commit` без неё просто отказывается работать. Имя машины
    отдельное от человеческого намеренно — по `git log --author` должно быть
    видно, что материал завела она.

    `safe.directory` — про владельца: репозиторий примонтирован с хоста, и его
    владелец совпадает с процессом в контейнере не всегда. Git в такой
    ситуации отказывается работать целиком, и отказ выглядит как поломка
    выпуска, а не как несовпадение uid.
    """
    return [
        "-c",
        f"user.name={settings.news_git_name}",
        "-c",
        f"user.email={settings.news_git_email}",
        "-c",
        f"safe.directory={cwd}",
    ]


async def git(*args: str, cwd: Path) -> str:
    """Запускает git и возвращает вывод."""
    process = await asyncio.create_subprocess_exec(
        "git",
        *_identity(cwd),
        *args,
        cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await asyncio.wait_for(process.communicate(), timeout=GIT_TIMEOUT)
    except TimeoutError as exc:
        process.kill()
        raise PublishError(f"git {args[0]} не ответил за {GIT_TIMEOUT} секунд") from exc
    if process.returncode != 0:
        raise PublishError(f"git {args[0]}: {err.decode()[:200]}")
    return out.decode().strip()


def snapshot(paths: list[Path]) -> dict[Path, str | None]:
    """Содержимое файлов до выпуска; None — файла не было."""
    return {path: path.read_text(encoding="utf-8") if path.exists() else None for path in paths}


def restore(before: dict[Path, str | None]) -> None:
    """Возвращает файлы материалов к виду до выпуска."""
    for path, text in before.items():
        if text is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(text, encoding="utf-8")


async def unchanged(paths: list[str], cwd: Path) -> bool:
    """Не изменилось ли ничего из перечисленного против последнего коммита."""
    staged = await git("diff", "--cached", "--name-only", "--", *paths, cwd=cwd)
    return not staged.strip()
