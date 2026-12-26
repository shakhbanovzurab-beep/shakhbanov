"""Озвучка материала — команда, а не кнопка в админке.

    python -m app.features.audio.voice content/posts/lebon-psihologiya-narodov-i-mass.md
    python -m app.features.audio.voice --all
    python -m app.features.audio.voice --check --all
    python -m app.features.audio.voice --force --locale ru content/posts/rfm-analiz.md

Тем же порядком, что и публикация, и по той же причине: материал живёт файлом,
и всё, что из этого файла выводится, должно выводиться командой, которую видно
в истории. Форма в админке, запускающая синтез на десятки минут и на реальные
деньги, — это кнопка, про которую через месяц никто не помнит, кто и когда её
нажимал.

Озвучка **не** идёт следом за публикацией сама. Публикация обязана быть
быстрой и бесплатной: она случается на каждую правку опечатки, а синтез стоит
минут и денег. Публикация лишь помечает устаревшую запись — кнопка «Слушать»
гаснет сразу, — а пересобрать её решает человек. Пересборка при этом дешевле,
чем кажется: переозвучиваются только изменившиеся предложения.
"""

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Final

# Реестр моделей: без него SQLAlchemy не связывает отношения между слайсами.
from app import models as _models  # noqa: F401
from app.core.config import settings
from app.core.db import session_factory
from app.core.logging import configure_logging, get_logger
from app.features.audio.models import PostAudio
from app.features.audio.service import AudioBuilder, BuildResult
from app.features.audio.tts import close_speech_client
from app.features.posts.md_files import DEFAULT_CONTENT_DIR, collect
from app.features.posts.md_redirects import find_post
from app.features.posts.models import Post, PostTranslation
from app.features.posts.publishing import affected_paths, cache_tags
from app.shared.enums import AudioStatus, Locale
from app.shared.revalidate import revalidate_frontend

log = get_logger(__name__)

_SECONDS_IN_MINUTE: Final = 60
_MS_IN_SECOND: Final = 1000
_BYTES_IN_MB: Final = 1024 * 1024
#: Сколько замечаний аудита печатать целиком. Остальные считаются числом:
#: отчёт на триста строк никто не читает, а он целиком лежит в базе.
_SHOWN_FINDINGS: Final = 12


def _say(line: str) -> None:
    """Пишет строку отчёта. Через поток, а не `print`: команда печатает отчёт,
    а не отлаживается, и вывод должен уходить туда же, куда его перенаправили."""
    sys.stdout.write(f"{line}\n")


def _warn(line: str) -> None:
    """Пишет строку об отказе в поток ошибок."""
    sys.stderr.write(f"{line}\n")


def _clock(milliseconds: int) -> str:
    """Длительность в виде «12:34»."""
    seconds = milliseconds // _MS_IN_SECOND
    return f"{seconds // _SECONDS_IN_MINUTE}:{seconds % _SECONDS_IN_MINUTE:02d}"


def _describe(record: PostAudio | None) -> str:
    """Строка состояния дорожки для вывода `--check`."""
    if record is None:
        return "нет"
    if record.status == AudioStatus.READY:
        return (
            f"{record.status.value}, {_clock(record.duration_ms)}, "
            f"{record.size_bytes / _BYTES_IN_MB:.1f} МБ, "
            f"{record.segment_count} кусков, аудит {record.audit_score:.3f}, "
            f"голос {record.voice}"
        )
    if record.failure:
        return f"{record.status.value}: {record.failure.splitlines()[0][:160]}"
    return record.status.value


def _report(translation: PostTranslation, result: BuildResult) -> None:
    """Печатает итог сборки одной языковой версии."""
    verdict = result.verdict
    _say(
        f"  {translation.locale.value}: {_clock(result.audio.duration_ms)}, "
        f"{result.audio.size_bytes / _BYTES_IN_MB:.1f} МБ, "
        f"синтезировано {result.synthesized}, взято из прошлой записи {result.reused}",
    )
    _say(
        f"     аудит: {verdict.score:.3f}, прослушано {verdict.listened} кусков, "
        f"замечаний {len(verdict.findings)}",
    )
    for finding in verdict.findings[:_SHOWN_FINDINGS]:
        _say(f"       [{finding.ordinal}] {finding.kind}: {finding.detail}")
    if len(verdict.findings) > _SHOWN_FINDINGS:
        _say(f"       … ещё {len(verdict.findings) - _SHOWN_FINDINGS} в отчёте")


def _wanted(post: Post, only: Locale | None) -> list[PostTranslation]:
    """Языковые версии, которые надо озвучить."""
    return [tr for tr in post.translations if only is None or tr.locale == only]


async def _voice_one(
    builder: AudioBuilder,
    translation: PostTranslation,
    *,
    force: bool,
) -> bool:
    """Собирает одну языковую версию. Возвращает признак успеха."""
    try:
        result = await builder.build(translation, force=force)
    except Exception as exc:  # noqa: BLE001 — отказ одной версии не роняет остальные
        _warn(f"  {translation.locale.value}: не собрана — {exc}")
        return False
    _report(translation, result)
    return True


async def _run(paths: list[Path], *, only: Locale | None, force: bool, check: bool) -> int:
    """Озвучивает названные материалы. Возвращает код выхода команды."""
    try:
        failures = await _walk(paths, only=only, force=force, check=check)
    finally:
        # Общий клиент держит соединения с провайдером открытыми между
        # фразами. Процесс заканчивается здесь, и закрыть их должен он.
        await close_speech_client()
    return 1 if failures else 0


async def _walk(paths: list[Path], *, only: Locale | None, force: bool, check: bool) -> int:
    """Проходит по материалам; возвращает число неудач."""
    materials = collect(paths)
    if not materials:
        _warn("Материалов не найдено")
        return 1

    failures = 0
    async with session_factory() as session:
        for material in materials:
            post = await find_post(session, material)
            if post is None:
                _say(f"{material.identifier}: материал не опубликован — сначала publish.sh")
                failures += 1
                continue

            builder = AudioBuilder(session)
            _say(material.identifier)
            for translation in _wanted(post, only):
                if check:
                    record = await builder.record_for(translation.id)
                    _say(f"  {translation.locale.value}: {_describe(record)}")
                    continue
                if not await _voice_one(builder, translation, force=force):
                    failures += 1
                # Запись после каждой версии: синтез идёт минутами, и обрыв на
                # английской не должен стоить готовой русской.
                await session.commit()

            if not check:
                # Страница статьи кэшируется на минуты, и без сброса кнопка
                # «Слушать» появилась бы у читателя с опозданием — или не
                # появилась бы вовсе, если кэш обновится позже правки.
                await revalidate_frontend(
                    cache_tags(post),
                    affected_paths(post),
                    reason=f"voice:{post.slug}",
                )
    return failures


def _arguments(argv: list[str]) -> argparse.Namespace:
    """Разбирает аргументы команды."""
    parser = argparse.ArgumentParser(
        prog="voice",
        description="Озвучивает материалы блога и проверяет результат аудитом.",
    )
    parser.add_argument("paths", nargs="*", type=Path, help="Файлы материалов")
    parser.add_argument("--all", action="store_true", help="Весь каталог материалов")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Переозвучить даже то, что совпадает с текстом: смена голоса или модели",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Только показать состояние дорожек, ничего не синтезируя",
    )
    parser.add_argument(
        "--locale",
        choices=[item.value for item in Locale],
        help="Озвучить только эту языковую версию",
    )
    return parser.parse_args(argv)


def _paths(args: argparse.Namespace) -> list[Path]:
    """Пути материалов: явные или весь каталог."""
    if args.paths:
        return list(args.paths)
    return [DEFAULT_CONTENT_DIR] if args.all else []


def main() -> None:
    """Точка входа команды."""
    configure_logging()
    args = _arguments(sys.argv[1:])
    paths = _paths(args)
    if not paths:
        _warn("Укажите файлы материалов или --all")
        raise SystemExit(1)
    if not args.check and settings.openrouter_api_key is None:
        _warn("Синтезатор не настроен: задайте OPENROUTER_API_KEY")
        raise SystemExit(1)

    code = asyncio.run(
        _run(
            paths,
            only=Locale(args.locale) if args.locale else None,
            force=args.force,
            check=args.check,
        ),
    )
    raise SystemExit(code)


if __name__ == "__main__":
    main()
