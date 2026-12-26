"""Загрузка карты переезда из CSV в таблицу `redirects`.

Формат файла — тот же, что у `docs/seo/inventory/redirect-map-*.csv`:

    old_url,kind,proposed_new_url,status,reason,priority

Импортируются только строки с принятым решением: `MIGRATED`, `UNCHANGED` и
`GONE`. `UNKNOWN` пропускается молча в базу и громко в отчёт — это позиция,
которую владелец ещё не решил, и придумывать за него цель редиректа нельзя.
"""

import asyncio
import csv
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import delete, select

# Реестр моделей: без него SQLAlchemy не связывает отношения между слайсами.
from app import models as _models  # noqa: F401
from app.core.db import session_factory
from app.core.logging import configure_logging, get_logger
from app.features.seo.models import Redirect
from app.features.seo.redirects import normalize_path

log = get_logger(__name__)

# Решения, которые превращаются в правило. Остальное — не решено.
DECIDED = {"MIGRATED", "UNCHANGED", "GONE"}
UNDECIDED = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class Report:
    """Что сделал импорт: числа для отчёта о готовности миграции."""

    total: int = 0
    imported: int = 0
    undecided: int = 0
    skipped_same: int = 0
    rejected: list[str] | None = None


def _path_of(value: str) -> str | None:
    """Путь из адреса — хоть абсолютного, хоть уже относительного."""
    raw = value.strip()
    if not raw:
        return None
    path = urlparse(raw).path if "://" in raw else raw
    return normalize_path(path)


def _rules(rows: list[dict[str, str]]) -> tuple[list[Redirect], Report]:
    """Превращает строки файла в правила, отделяя нерешённое от ошибочного."""
    rules: list[Redirect] = []
    rejected: list[str] = []
    undecided = same = 0

    for row in rows:
        decision = (row.get("status") or "").strip().upper()
        old = _path_of(row.get("old_url", ""))
        new = _path_of(row.get("proposed_new_url", ""))
        reason = (row.get("reason") or "").strip() or None

        if old is None:
            rejected.append(f"строка без старого адреса: {row}")
            continue
        if decision == UNDECIDED or decision not in DECIDED:
            undecided += 1
            continue
        if decision == "GONE":
            rules.append(Redirect(old_path=old, new_path=None, status=410, reason=reason))
            continue
        if new is None:
            rejected.append(f"{old}: решение {decision} без нового адреса")
            continue
        if new == old:
            # Адрес не менялся: правило «сам на себя» — это вечный цикл,
            # а не редирект.
            same += 1
            continue
        rules.append(Redirect(old_path=old, new_path=new, status=301, reason=reason))

    return rules, Report(len(rows), len(rules), undecided, same, rejected)


def _chains(rules: list[Redirect]) -> list[str]:
    """Правила, цель которых сама является чьим-то источником.

    Цепочка `A → B → C` запрещена: каждый лишний переход теряет вес и время
    обхода, а собственный стандарт проекта её прямо запрещает. Проверка стоит
    до записи — цепочку дешевле не создать, чем потом искать по логам.
    """
    sources = {rule.old_path for rule in rules}
    return [
        f"{rule.old_path} → {rule.new_path}: цель сама редиректится дальше"
        for rule in rules
        if rule.new_path is not None and rule.new_path in sources
    ]


async def load(path: Path, *, replace: bool = True) -> Report:
    """Читает файл и записывает правила. `replace` очищает прежнюю карту."""
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    rules, report = _rules(rows)
    broken = _chains(rules)
    if broken:
        raise ValueError("карта переезда содержит цепочки:\n  " + "\n  ".join(broken))

    async with session_factory() as session:
        if replace:
            await session.execute(delete(Redirect))
        else:
            known = set((await session.scalars(select(Redirect.old_path))).all())
            rules = [rule for rule in rules if rule.old_path not in known]
        session.add_all(rules)
        await session.commit()

    log.info(
        "redirect_map_loaded",
        total=report.total,
        imported=report.imported,
        undecided=report.undecided,
    )
    return report


def main() -> None:
    """`python -m app.features.seo.redirect_import <файл.csv>`.

    Отчёт уходит в structlog, а не в `print`: тот же вывод читают и человек в
    терминале, и сборщик логов в день переключения, когда важно, сколько строк
    осталось нерешёнными.
    """
    configure_logging()
    if len(sys.argv) < 2:  # noqa: PLR2004 — имя программы плюс путь к файлу
        log.error("redirect_import_usage", hint="python -m app.features.seo.redirect_import ФАЙЛ")
        raise SystemExit(2)

    report = asyncio.run(load(Path(sys.argv[1])))
    log.info(
        "redirect_import_report",
        total=report.total,
        imported=report.imported,
        undecided=report.undecided,
        unchanged=report.skipped_same,
    )
    for item in report.rejected or []:
        log.error("redirect_import_rejected", row=item)
    if report.rejected:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
