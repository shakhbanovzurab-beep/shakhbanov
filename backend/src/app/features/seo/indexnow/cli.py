"""Гонец с хоста: посмотреть, спланировать, отправить, завести журнал.

    deploy/scripts/indexnow.sh status                   # ограничения, очередь, журнал
    deploy/scripts/indexnow.sh plan [--legacy]          # что ушло бы сейчас; ничего не шлёт
    deploy/scripts/indexnow.sh sync                     # обычная сверка, порог в силе
    deploy/scripts/indexnow.sh sync --bulk [--legacy]   # массовая отправка — только руками
    deploy/scripts/indexnow.sh seed                     # завести журнал без отправки
    deploy/scripts/indexnow.sh forget URL --reason ...  # снять адрес с очереди без отправки

Ручной прогон не обходит ни одного ограничения T-50: на тестовом стенде и без
ключа команда отказывается так же, как задача расписания. `--bulk` снимает
только порог массовой отправки и требование заведённого журнала — и только
потому, что его набрал человек.
"""

import argparse
import asyncio
import sys
from typing import TextIO

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Реестр моделей: без него SQLAlchemy не связывает отношения между слайсами.
from app import models as _models  # noqa: F401
from app.core.config import settings
from app.core.db import session_factory
from app.core.logging import configure_logging
from app.features.seo.indexnow import guard, journal
from app.features.seo.indexnow.jobs import clients, run_once
from app.features.seo.indexnow.models import IndexNowBatch, UrlKind
from app.features.seo.indexnow.sync import IndexNowSync, Options

# Коды выхода: 0 — сделано, 2 — отказ по ограничениям, 3 — нечего делать
# или прогон уже идёт.
REFUSED = 2
NOTHING = 3
_RECENT = 5


def _numbers(out: TextIO, title: str, body: dict[str, object]) -> None:
    """Строка отчёта: заголовок и числа прогона."""
    shown = ", ".join(f"{key}={value}" for key, value in body.items() if value not in (None, 0))
    out.write(f"{title}: {shown or 'изменений нет'}\n")


async def _journal_summary(session: AsyncSession, out: TextIO) -> None:
    """Очередь, проблемы и последние записи журнала."""
    rows = await journal.load(session)
    live = sum(1 for row in rows.values() if row.notified_kind == UrlKind.LIVE)
    gone = sum(1 for row in rows.values() if row.notified_kind == UrlKind.GONE)
    out.write(f"Журнал: адресов {len(rows)}, живых {live}, ушедших {gone}\n")
    out.write(f"Журнал заведён: {'да' if await journal.initialized(session) else 'нет'}\n")
    stuck = await journal.problems(session)
    out.write(f"Ждут разрешения проблемы: {len(stuck)}\n")
    for row in stuck:
        since = row.problem_since.isoformat() if row.problem_since else "?"
        out.write(f"  {row.url}\n    с {since}, попыток {row.attempts}: {row.problem}\n")
    recent = await session.scalars(
        select(IndexNowBatch).order_by(IndexNowBatch.created_at.desc()).limit(_RECENT),
    )
    for batch in recent:
        code = batch.status_code if batch.status_code is not None else "—"
        out.write(
            f"  {batch.created_at:%Y-%m-%d %H:%M} {batch.reason}/{batch.outcome}: "
            f"адресов {batch.url_count}, ответ {code}\n",
        )


async def status() -> int:
    """Ограничения, порог и состояние журнала."""
    out = sys.stdout
    refusal = guard.refusal()
    out.write(f"Отправка: {'разрешена' if refusal is None else 'запрещена — ' + refusal}\n")
    out.write(f"Хост: {settings.site_url}, порог автоматики: {settings.indexnow_max_batch}\n")
    async with session_factory() as session:
        await _journal_summary(session, out)
    return 0


async def plan(*, legacy: bool) -> int:
    """Печатает план, ничего не отправляя и не записывая."""
    out = sys.stdout
    refusal = guard.refusal()
    if refusal is not None:
        out.write(f"Внимание: отправка сейчас запрещена — {refusal}\n")
    async with session_factory() as session, clients() as (site, api):
        planned, _ = await IndexNowSync(session, site, api).plan(legacy=legacy)
    for change in planned.changes:
        out.write(f"{change.kind.value:4} {change.url}  ({change.why})\n")
    out.write(
        f"Всего изменений: {len(planned.changes)}; "
        f"порог автоматики {settings.indexnow_max_batch}\n",
    )
    return 0


async def sync(*, bulk: bool, legacy: bool) -> int:
    """Прогон сверки с отправкой."""
    if legacy and not bulk:
        sys.stderr.write("--legacy допустим только вместе с --bulk\n")
        return REFUSED
    report = await run_once(Options(bulk=bulk, legacy=legacy, reason="bulk" if bulk else "manual"))
    _numbers(sys.stdout, "sync", report)
    if "skipped" in report:
        return NOTHING
    return REFUSED if report.get("refused") else 0


async def seed() -> int:
    """Заводит журнал текущим состоянием карты, ничего не отправляя."""
    async with session_factory() as session, clients() as (site, api):
        report = await IndexNowSync(session, site, api).seed()
    _numbers(sys.stdout, "seed", report.as_dict())
    return REFUSED if report.refused else 0


async def forget(url: str, reason: str) -> int:
    """Снимает адрес с очереди без отправки, с причиной в журнале."""
    async with session_factory() as session, clients() as (site, api):
        done = await IndexNowSync(session, site, api).forget(url, reason)
    sys.stdout.write("снят с очереди\n" if done else "адреса нет в очереди\n")
    return 0 if done else NOTHING


def _arguments(argv: list[str]) -> argparse.Namespace:
    """Разбирает аргументы команды."""
    parser = argparse.ArgumentParser(prog="indexnow", description="Гонец: уведомления IndexNow")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="ограничения, очередь и журнал")
    planned = commands.add_parser("plan", help="что ушло бы сейчас; ничего не шлёт")
    planned.add_argument("--legacy", action="store_true", help="со старыми адресами (T-52)")
    run = commands.add_parser("sync", help="сверка с отправкой")
    run.add_argument("--bulk", action="store_true", help="снять порог массовой отправки")
    run.add_argument("--legacy", action="store_true", help="добавить старые адреса (T-52)")
    commands.add_parser("seed", help="завести журнал без отправки")
    drop = commands.add_parser("forget", help="снять адрес с очереди без отправки")
    drop.add_argument("url", help="адрес целиком, https://…")
    drop.add_argument("--reason", required=True, help="почему адрес снимается")
    return parser.parse_args(argv)


def main() -> None:
    """Точка входа команды."""
    configure_logging()
    args = _arguments(sys.argv[1:])
    if args.command == "status":
        sys.exit(asyncio.run(status()))
    if args.command == "plan":
        sys.exit(asyncio.run(plan(legacy=args.legacy)))
    if args.command == "sync":
        sys.exit(asyncio.run(sync(bulk=args.bulk, legacy=args.legacy)))
    if args.command == "seed":
        sys.exit(asyncio.run(seed()))
    sys.exit(asyncio.run(forget(args.url, args.reason)))


if __name__ == "__main__":
    main()
