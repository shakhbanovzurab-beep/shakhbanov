"""База нарушений стратегии у материалов, опубликованных до правила.

Правило, появившееся позже материалов, не может сразу остановить их правку:
у восемнадцати статей нет обложек и разделов «Источники», а запрет «для всех»
означал бы, что нельзя исправить даже опечатку. Поэтому устроено как предел
длины файлов (`deploy/scripts/line_limits.py`):

- новый материал и новое нарушение у старого отклоняются сразу;
- записанные нарушения старых материалов пропускаются, но печатаются как долг;
- исправленное убирается из базы командой `ratchet` — добавить в базу она
  не может, и руками туда не добавляют.

    python -m app.features.posts.strategy_baseline ratchet [каталог]
"""

import json
import sys
from pathlib import Path
from typing import Final

from app.features.posts.md_files import DEFAULT_CONTENT_DIR, Material, collect
from app.features.posts.md_strategy import Violation, material_violations

BASELINE: Final = Path(__file__).with_name("strategy_baseline.json")

Baseline = dict[str, list[str]]


def load(path: Path = BASELINE) -> Baseline:
    """База: файл материала → номера требований, которые ему пока прощены."""
    if not path.is_file():
        return {}
    data: Baseline = json.loads(path.read_text(encoding="utf-8"))
    return data


def _forgiven(violation: Violation, baseline: Baseline) -> bool:
    return violation.rule in baseline.get(violation.file, [])


def strategy_problems(material: Material, baseline: Baseline | None = None) -> list[str]:
    """Нарушения стратегии, которые останавливают публикацию."""
    known = load() if baseline is None else baseline
    return [str(v) for v in material_violations(material) if not _forgiven(v, known)]


def strategy_debt(material: Material, baseline: Baseline | None = None) -> list[str]:
    """Прощённые нарушения: публикацию не останавливают, но видны каждый раз."""
    known = load() if baseline is None else baseline
    return [f"долг стратегии — {v}" for v in material_violations(material) if _forgiven(v, known)]


def ratchet(materials: list[Material], path: Path = BASELINE) -> Baseline:
    """Сужает базу до того, что ещё нарушено. Новых записей не добавляет."""
    known = load(path)
    current = {(v.file, v.rule) for m in materials for v in material_violations(m)}
    narrowed = {
        name: kept
        for name, rules in sorted(known.items())
        if (kept := sorted(rule for rule in rules if (name, rule) in current))
    }
    path.write_text(json.dumps(narrowed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return narrowed


def main() -> None:
    """`ratchet [каталог]` — опустить базу к нынешнему состоянию материалов."""
    args = sys.argv[1:]
    if not args or args[0] != "ratchet":
        sys.exit("использование: python -m app.features.posts.strategy_baseline ratchet [каталог]")
    root = Path(args[1]) if len(args) > 1 else DEFAULT_CONTENT_DIR
    before = sum(len(rules) for rules in load().values())
    after = ratchet(collect(sorted(root.glob("*.md"))))
    sys.stdout.write(f"Долг стратегии: {before} → {sum(len(r) for r in after.values())}\n")


if __name__ == "__main__":
    main()
