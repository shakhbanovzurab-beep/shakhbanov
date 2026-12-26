#!/usr/bin/env python3
"""Предел длины файла: бэкенд — 300 строк кода, фронтенд — 200.

Считаются строки кода: пустые строки и строки, целиком занятые комментарием,
не в счёт. Докстринги и JSX считаются — это тоже то, что читают.

Файлы, которые были длиннее предела, когда правило ввели, перечислены в
`line-limits-baseline.json` со своей длиной на тот момент. Им позволено
только укорачиваться: вырасти выше записанного нельзя, а новый файл сверх
предела не пропускается вовсе. Когда такой файл разрезан, `ratchet`
опускает его запись или удаляет её — добавить запись он не может.

    line_limits.py check              # весь бэкенд и фронтенд
    line_limits.py check backend      # только бэкенд (или frontend)
    line_limits.py check FILE...      # только названные файлы (для хука)
    line_limits.py ratchet            # подтянуть базу к текущим длинам
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE = Path(__file__).with_name("line-limits-baseline.json")


@dataclass(frozen=True)
class Scope:
    name: str
    limit: int
    include: re.Pattern[str]
    exclude: re.Pattern[str] | None
    line_comment: tuple[str, ...]
    block_comments: bool


SCOPES = (
    Scope(
        name="backend",
        limit=300,
        include=re.compile(r"^backend/(src|tests)/.+\.py$"),
        # Ревизии схемы пишутся один раз и больше не правятся: делить их
        # ради предела значит ломать историю миграций.
        exclude=re.compile(r"^backend/src/app/migrations/versions/"),
        line_comment=("#",),
        block_comments=False,
    ),
    Scope(
        name="frontend",
        limit=200,
        include=re.compile(r"^frontend/src/.+\.(ts|tsx|js|jsx|mjs)$"),
        exclude=re.compile(r"\.d\.ts$"),
        line_comment=("//",),
        block_comments=True,
    ),
)


def scope_of(rel: str) -> Scope | None:
    for scope in SCOPES:
        if scope.include.search(rel) and not (scope.exclude and scope.exclude.search(rel)):
            return scope
    return None


def code_lines(path: Path, scope: Scope) -> int:
    count = 0
    in_block = False
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if in_block:
            in_block = "*/" not in line
            continue
        if not line or line.startswith(scope.line_comment):
            continue
        if scope.block_comments and line.startswith("/*"):
            in_block = "*/" not in line[2:]
            continue
        count += 1
    return count


def relative(arg: str) -> str:
    path = Path(arg)
    if not path.is_absolute():
        path = Path.cwd() / path
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return arg


def all_files(only: str | None = None) -> list[str]:
    found = []
    for top in ("backend/src", "backend/tests", "frontend/src"):
        if only and not top.startswith(only + "/"):
            continue
        for path in (ROOT / top).rglob("*"):
            rel = path.relative_to(ROOT).as_posix()
            if path.is_file() and "node_modules" not in rel and scope_of(rel):
                found.append(rel)
    return sorted(found)


def load_baseline() -> dict[str, int]:
    if not BASELINE.exists():
        return {}
    data: dict[str, int] = json.loads(BASELINE.read_text(encoding="utf-8"))
    return data


def measure(files: list[str]) -> dict[str, tuple[int, Scope]]:
    result = {}
    for rel in files:
        scope = scope_of(rel)
        path = ROOT / rel
        if scope and path.is_file():
            result[rel] = (code_lines(path, scope), scope)
    return result


def check(files: list[str]) -> int:
    baseline = load_baseline()
    problems = []
    for rel, (lines, scope) in measure(files).items():
        allowed = max(scope.limit, baseline.get(rel, 0))
        if lines <= allowed:
            continue
        if rel in baseline:
            problems.append(
                f"{rel}: {lines} строк кода, а в базе {baseline[rel]} — файл "
                f"сверх предела {scope.limit} не может расти, его нужно делить"
            )
        else:
            problems.append(f"{rel}: {lines} строк кода при пределе {scope.limit} ({scope.name})")
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print(
            "\nФайл делится по ответственности внутри своей фичи (Feature-First), "
            "а не механически пополам.",
            file=sys.stderr,
        )
        return 1
    return 0


def ratchet() -> int:
    baseline = load_baseline()
    current = measure(list(baseline))
    tightened = {}
    for rel, recorded in baseline.items():
        if rel not in current:
            continue
        lines, scope = current[rel]
        if lines > scope.limit:
            tightened[rel] = min(lines, recorded)
    BASELINE.write_text(
        json.dumps(dict(sorted(tightened.items())), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"В базе {len(tightened)} файлов (было {len(baseline)})")
    return 0


def main(argv: list[str]) -> int:
    command, *args = argv or ["check"]
    if command == "check":
        if not args or args == ["all"]:
            return check(all_files())
        if args[0] in {scope.name for scope in SCOPES}:
            return check(all_files(args[0]))
        return check([relative(arg) for arg in args])
    if command == "ratchet":
        return ratchet()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
