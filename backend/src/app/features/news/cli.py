"""Ручное управление новостной машиной.

Две обязанности, и обе появились из развёртывания, а не из желания удобства.

**Первая — выпуск.** Он единственный шаг машины, которому нужны файлы и
история git, и в воркере их нет: образ собран из одного `backend/`, `/app`
намеренно неизменяем, процесс работает от непривилегированного пользователя.
Дать воркеру репозиторий на запись значило бы дать долгоживущему процессу,
который управляется ответами моделей, право переписать что угодно в дереве и
в истории. Поэтому выпуск идёт тем же способом, что публикация статьи
человеком: одноразовый контейнер с примонтированным репозиторием, запущенный
`deploy/scripts/news.sh`.

**Вторая — рычаги.** У автономной машины должен быть способ посмотреть, что с
ней, и подтолкнуть один шаг, не дожидаясь его часа. Без этого единственная
доступная человеку операция — общий выключатель, то есть остановка всего
из-за одной заметки.

Ручной прогон не обходит ни одного предохранителя: выключенная машина не
работает и отсюда, замок на прогон берётся тот же, что у задачи расписания, а
пределы по числу публикаций и по расходу считаются по базе и не знают, кто их
спросил.
"""

import argparse
import asyncio
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import session_factory
from app.core.logging import configure_logging
from app.features.news import alarm
from app.features.news.cluster import Clusterer
from app.features.news.draft_models import NewsDraft, NewsPublication
from app.features.news.ingest import Ingestor
from app.features.news.judge import Judge
from app.features.news.limits import allowance, budget
from app.features.news.locking import only_one
from app.features.news.models import NewsCandidate, NewsEvent
from app.features.news.monitor import Monitor
from app.features.news.newsroom import Newsroom
from app.features.news.publisher import MAX_POSTS, Publisher
from app.features.news.radar import Radar
from app.features.news.report import send as send_report
from app.features.news.service import Discovery

#: Шаг конвейера: прогон и его числа.
type Stage = Callable[[AsyncSession], Awaitable[dict[str, object]]]


async def _discover(session: AsyncSession) -> dict[str, object]:
    """Опрос лент и карт сайта."""
    return (await Discovery(session).run()).as_dict()


async def _radar(session: AsyncSession) -> dict[str, object]:
    """Поисковый радар: события, которых нет в лентах."""
    return (await Radar(session).run()).as_dict()


async def _ingest(session: AsyncSession) -> dict[str, object]:
    """Чтение страниц кандидатов."""
    return (await Ingestor(session).run()).as_dict()


async def _cluster(session: AsyncSession) -> dict[str, object]:
    """Сборка находок в события."""
    return (await Clusterer(session).run()).as_dict()


async def _judge(session: AsyncSession) -> dict[str, object]:
    """Оценка событий и запись решений."""
    return (await Judge(session).run()).as_dict()


async def _write(session: AsyncSession) -> dict[str, object]:
    """Письмо по событиям, которые решено писать."""
    return (await Newsroom(session).run()).as_dict()


async def _monitor(session: AsyncSession) -> dict[str, object]:
    """Слежение за выпущенным."""
    return (await Monitor(session).run()).as_dict()


async def _report(session: AsyncSession) -> dict[str, object]:
    """Отчёт человеку."""
    daily = await send_report(session)
    return {
        "published": daily.published,
        "candidates": daily.candidates,
        "spent_usd": daily.spent.spent_usd,
        "stalled": daily.stalled,
    }


STAGES: Final[dict[str, Stage]] = {
    "discover": _discover,
    "radar": _radar,
    "ingest": _ingest,
    "cluster": _cluster,
    "judge": _judge,
    "write": _write,
    "monitor": _monitor,
    "report": _report,
}

#: Под каким именем шаг занимает замок. Имя берётся от задачи расписания, а не
#: от команды: замок общий, и ручной прогон обязан встретиться с тем же
#: замком, что и задача, иначе оба пойдут разом. Совпадающие имена здесь не
#: перечислены — их выдаёт само имя шага.
STAGE_LOCKS: Final[dict[str, str]] = {"report": "daily"}

#: Замок выпуска. Задачи расписания у него нет — выпуск идёт с хоста, — но
#: двух одновременных выпусков быть не должно: уникальность по событию спасёт
#: от второй строки в базе, а от второго коммита в git не спасёт ничто.
PUBLISH_LOCK: Final = "publish"


def _line(title: str, body: dict[str, object]) -> str:
    """Строка отчёта о прогоне: имя шага и его числа."""
    numbers = ", ".join(f"{key}={value}" for key, value in body.items())
    return f"{title}: {numbers}\n"


async def _counts(session: AsyncSession) -> dict[str, object]:
    """Что сейчас в базе у машины.

    Считается по состояниям, а не по всему подряд: полезен не размер таблицы,
    а то, где именно поток встал. Застрявший этап виден сразу — у него растёт
    своя строка, а у следующего не растёт ничего.
    """
    candidates = await session.execute(
        select(NewsCandidate.state, func.count()).group_by(NewsCandidate.state),
    )
    events = await session.execute(
        select(NewsEvent.state, func.count()).group_by(NewsEvent.state),
    )
    drafts = await session.execute(
        select(NewsDraft.state, func.count()).group_by(NewsDraft.state),
    )
    published = await session.scalar(select(func.count()).select_from(NewsPublication))
    return {
        "candidates": {str(state.value): count for state, count in candidates.all()},
        "events": {str(state.value): count for state, count in events.all()},
        "drafts": {str(state.value): count for state, count in drafts.all()},
        "published_total": int(published or 0),
    }


async def status() -> int:
    """Печатает состояние машины."""
    async with session_factory() as session:
        counts = await _counts(session)
        spent = await budget(session)
        permit = allowance(spent)

    out = sys.stdout
    out.write(f"Машина: {'включена' if settings.news_enabled else 'выключена'}\n")
    out.write(f"За сутки: публикаций {spent.published}, расход ${spent.spent_usd:.4f}\n")
    out.write(f"Разрешено: писать {permit.may_write}, выпускать {permit.may_publish}\n")
    if permit.reason:
        out.write(f"Причина: {permit.reason}\n")
    for name, value in counts.items():
        out.write(f"{name}: {value}\n")
    return 0


async def run_stage(name: str) -> int:
    """Прогоняет один шаг конвейера."""
    if not settings.news_enabled:
        sys.stderr.write("Машина выключена: NEWS_ENABLED=false\n")
        return 2
    step = STAGES[name]
    async with only_one(STAGE_LOCKS.get(name, name)) as mine:
        if not mine:
            sys.stderr.write(f"Шаг {name} уже идёт\n")
            return 3
        async with session_factory() as session:
            report = await step(session)
    sys.stdout.write(_line(name, report))
    return 0


async def publish(limit: int, root: Path) -> int:
    """Выпускает готовые черновики: файл, коммит, публикация."""
    if not settings.news_enabled:
        sys.stderr.write("Машина выключена: NEWS_ENABLED=false\n")
        return 2
    if not (root / ".git").exists():
        # Проверка стоит здесь, а не в публикаторе: он работает и в тестах, где
        # репозитория нет. Здесь же отсутствие истории означает забытое
        # монтирование, и узнать об этом до записи файлов дешевле, чем после.
        sys.stderr.write(f"В {root} нет репозитория: нечем записать историю\n")
        return 4

    async with only_one(PUBLISH_LOCK) as mine:
        if not mine:
            sys.stderr.write("Выпуск уже идёт\n")
            return 3
        # Выпуск идёт с хоста, мимо задач воркера, и сторож нужен ему отдельно:
        # в ночь на 13 октября молча падал именно он (`alarm.py`).
        try:
            async with session_factory() as session:
                report = await Publisher(session, root).run(limit)
        except Exception as exc:
            await alarm.failed("publish", exc)
            raise
        await alarm.recovered("publish")
    sys.stdout.write(_line("publish", report.as_dict()))
    return 1 if report.failed else 0


def _arguments(argv: list[str]) -> argparse.Namespace:
    """Разбирает аргументы команды."""
    parser = argparse.ArgumentParser(
        prog="news",
        description="Ручное управление новостной машиной",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="что сейчас с машиной")

    stage = commands.add_parser("run", help="прогнать один шаг конвейера")
    stage.add_argument("stage", choices=sorted(STAGES), help="шаг")

    release = commands.add_parser("publish", help="выпустить готовые черновики")
    release.add_argument(
        "--limit",
        type=int,
        default=MAX_POSTS,
        help=f"сколько материалов выпустить за раз (по умолчанию {MAX_POSTS})",
    )
    release.add_argument(
        "--root",
        type=Path,
        default=Path(settings.news_repo_root),
        help="корень репозитория внутри контейнера",
    )
    return parser.parse_args(argv)


def main() -> None:
    """Точка входа команды."""
    configure_logging()
    args = _arguments(sys.argv[1:])
    if args.command == "status":
        sys.exit(asyncio.run(status()))
    if args.command == "run":
        sys.exit(asyncio.run(run_stage(args.stage)))
    sys.exit(asyncio.run(publish(args.limit, args.root)))


if __name__ == "__main__":
    main()
