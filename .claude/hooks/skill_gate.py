#!/usr/bin/env python3
"""Хуки Claude Code: какие скиллы подключить под задачу и что проверить в конце.

Карта областей — `domains.json` рядом: для каждой области пути, слова
запроса, обязательные и рекомендуемые скиллы и итоговые проверки.

    skill_gate.py prompt   # UserPromptSubmit: подсказать скиллы по тексту запроса
    skill_gate.py edit     # PreToolUse Edit|Write: не дать править без скиллов
    skill_gate.py bash     # PreToolUse Bash: то же для записи командой в охраняемые пути
    skill_gate.py limit    # PostToolUse Edit|Write: предел длины файла
    skill_gate.py stop     # Stop: python-doctor + mypy, react-doctor, материалы

Правка мимо Edit/Write (sed, heredoc) в обычных путях обходит `edit` и
`limit`, но не `stop`: он смотрит на рабочее дерево через git. Для областей с
`bash_guard` (материалы) запись командой проверяется так же, как Edit.

Документ из `reads` считается прочитанным, только если результаты Read в
сессии покрыли все его строки: стратегия длиннее одного вызова Read, и первая
страница без гейтов §21 — не прочтение.

Выключатель на крайний случай — `SKILL_GATE_OFF=1` в окружении Claude Code.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or HERE.parents[1])
CONFIG = json.loads((HERE / "domains.json").read_text(encoding="utf-8"))
STATE = HERE / ".state.json"

# Сколько раз подряд Stop может вернуть Claude к работе из-за одной и той же
# проверки. Без потолка неисправимая поломка (сеть, сломанный uv) зациклила бы
# сессию; после него проверка не блокирует, а только сообщает человеку.
MAX_STOP_BLOCKS = 3
OUTPUT_TAIL = 60


def emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False))


def relative(path: str) -> str:
    try:
        return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path


def domains_for_path(rel: str) -> list[dict[str, Any]]:
    return [d for d in CONFIG["domains"] if any(re.search(p, rel) for p in d["paths"])]


def keyword_pattern(word: str) -> str:
    # Короткие слова («ui», «rss», «leo») — только целиком, иначе «ui» нашлось
    # бы в «build», а «geo» — в «geometry». Длинные — по началу слова, чтобы
    # «миграци» ловило и «миграция», и «миграции».
    tail = r"\b" if len(word) <= 4 else ""
    return r"(?<!\w)" + re.escape(word) + tail


# Выделение в редакторе и открытый файл IDE подмешивает в текст запроса.
# Это контекст, а не сам запрос: выделенная стратегия на 700 строк иначе
# «касается» всех областей сразу.
IDE_CONTEXT = re.compile(
    r"<(ide_selection|ide_opened_file|system-reminder)\b[^>]*>.*?</\1>", re.S
)


def domains_for_prompt(text: str) -> list[dict[str, Any]]:
    low = IDE_CONTEXT.sub("", text).lower()
    return [
        d for d in CONFIG["domains"]
        if any(re.search(keyword_pattern(k), low) for k in d["keywords"])
    ]


def transcripts(event: dict[str, Any]) -> list[str]:
    texts = []
    for key in ("transcript_path", "agent_transcript_path"):
        path = event.get(key)
        if path and Path(path).is_file():
            texts.append(Path(path).read_text(encoding="utf-8", errors="replace"))
    return texts


NUMBERED_LINE = re.compile(r"(?m)^\s*(\d+)\t")


def _blocks(text: str) -> list[dict[str, Any]]:
    """Блоки сообщений транскрипта: вызовы инструментов и их результаты."""
    found: list[dict[str, Any]] = []
    for line in text.splitlines():
        if '"Read"' not in line and '"tool_result"' not in line:
            continue
        try:
            content = (json.loads(line).get("message") or {}).get("content")
        except ValueError:
            continue
        if isinstance(content, list):
            found.extend(block for block in content if isinstance(block, dict))
    return found


def _result_text(block: dict[str, Any]) -> str:
    content = block.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(part.get("text", "") for part in content if isinstance(part, dict))
    return ""


def _line_count(rel: str) -> int | None:
    try:
        return len((ROOT / rel).read_text(encoding="utf-8").splitlines())
    except (OSError, ValueError):
        return None


def read_documents(event: dict[str, Any]) -> set[str]:
    """Файлы проекта, прочитанные в сессии инструментом Read целиком.

    Строки берутся из самих результатов Read, а не из аргументов вызова:
    длинный файл инструмент обрезает, и вызов без `offset` ещё не значит,
    что прочитан весь файл.
    """
    # Покрытие считается только у обязательных документов: прочие Read
    # (картинки, код) хуку не нужны, а разбирать их результаты — лишняя работа.
    wanted = {doc for d in CONFIG["domains"] for doc in d.get("reads", {})}
    paths: dict[str, str] = {}
    covered: dict[str, set[int]] = {}
    for text in transcripts(event):
        for block in _blocks(text):
            if block.get("type") == "tool_use" and block.get("name") == "Read":
                path = (block.get("input") or {}).get("file_path")
                if path and relative(path) in wanted:
                    paths[block.get("id", "")] = relative(path)
            elif block.get("type") == "tool_result" and block.get("tool_use_id") in paths:
                rel = paths[block["tool_use_id"]]
                numbers = {int(n) for n in NUMBERED_LINE.findall(_result_text(block))}
                covered.setdefault(rel, set()).update(numbers)
    done = set()
    for rel, lines in covered.items():
        total = _line_count(rel)
        if total is None or set(range(1, total + 1)) <= lines:
            done.add(rel)
    return done


def loaded_skills(event: dict[str, Any]) -> set[str]:
    """Скиллы, уже подключённые в сессии: вызовы Skill и набранные /команды."""
    found: set[str] = set()
    for text in transcripts(event):
        found.update(re.findall(r'"skill"\s*:\s*"([^"\\]+)"', text))
        found.update(re.findall(r"<command-name>/?([\w:.-]+)</command-name>", text))
    # Скилл плагина зовётся «плагин:имя» — сравниваем по имени.
    return found | {name.rsplit(":", 1)[-1] for name in found}


def skills_brief(domains: list[dict[str, Any]]) -> str:
    lines = []
    for d in domains:
        lines.append(f"• {d['title']}: обязательно — {', '.join(d['required'])}.")
        for doc, why in d.get("reads", {}).items():
            lines.append(f"    прочитать через Read: {doc} — {why}")
        for name, why in d.get("suggested", {}).items():
            lines.append(f"    – {name}: {why}")
        # Правила области, которые кодом не проверить: агент видит их в момент
        # запроса, а не узнаёт о них из отказа на публикации.
        lines.extend(f"    ! {rule}" for rule in d.get("rules", []))
        titles = [CONFIG["checks"][c]["title"] for c in d.get("checks", [])]
        if titles:
            lines.append(f"    итоговая проверка: {'; '.join(titles)}")
    return "\n".join(lines)


def on_prompt(event: dict[str, Any]) -> None:
    prompt = event.get("prompt", "")
    # Отчёты своих агентов и системные уведомления приходят тем же событием,
    # но это не запрос человека: подсказка на каждый из них — только шум.
    if re.match(r"\s*(<agent-message|<task-notification|<system-reminder|Another Claude session)", prompt):
        return
    domains = domains_for_prompt(prompt)
    if not domains:
        return
    emit({
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": (
                "Запрос касается областей, у которых в этом проекте свои скиллы. "
                "Подключи обязательные через Skill до первой правки кода "
                "(уже подключённые повторно не нужны), рекомендуемые — по задаче:\n"
                + skills_brief(domains)
                + "\nПравка файла области без её обязательных скиллов будет отклонена хуком."
            ),
        }
    })


# Признаки того, что команда пишет, а не читает: перенаправление, копирование,
# перенос, удаление, правка на месте, запись из скрипта, откат файла git.
BASH_WRITE = re.compile(
    r"(?<![<>&0-9])>{1,2}(?!&)|\btee\b|\b(cp|mv|rm|install|truncate)\b|sed\s+(-\w*i|--in-place)"
    r"|perl\s+-\w*[pi]|write_text|write_bytes|open\([^)]*['\"][wax]|git\s+(checkout|restore|apply|mv|rm)"
)


def on_bash(event: dict[str, Any]) -> None:
    """Запись командой в охраняемые пути проходит те же условия, что и Edit."""
    command = (event.get("tool_input") or {}).get("command", "")
    if not BASH_WRITE.search(command):
        return
    for domain in CONFIG["domains"]:
        guard = domain.get("bash_guard")
        if guard and re.search(guard, command):
            deny_unless_ready(event, [domain], guard)
            return


def on_edit(event: dict[str, Any]) -> None:
    tool_input = event.get("tool_input", {})
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not path:
        return
    rel = relative(path)
    domains = domains_for_path(rel)
    if not domains:
        return
    deny_unless_ready(event, domains, rel)


def deny_unless_ready(event: dict[str, Any], domains: list[dict[str, Any]], rel: str) -> None:
    """Отказывает, пока не подключены скиллы области и не прочитаны её документы."""
    have = loaded_skills(event)
    missing = list(dict.fromkeys(s for d in domains for s in d["required"] if s not in have))
    read = read_documents(event)
    unread = list(dict.fromkeys(doc for d in domains for doc in d.get("reads", {}) if doc not in read))
    if not missing and not unread:
        return
    steps = []
    if missing:
        steps.append(f"подключи скиллы через Skill: {', '.join(missing)}")
    if unread:
        steps.append(
            f"прочитай через Read целиком — все строки, длинный файл частями через offset: "
            f"{', '.join(unread)}"
        )
    emit({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                f"{rel} относится к области «{', '.join(d['title'] for d in domains)}». "
                f"Сначала {'; '.join(steps)} — затем повтори правку.\n" + skills_brief(domains)
            ),
        }
    })


def on_limit(event: dict[str, Any]) -> None:
    tool_input = event.get("tool_input", {})
    path = tool_input.get("file_path")
    if not path:
        return
    result = subprocess.run(
        [sys.executable, str(ROOT / "deploy/scripts/line_limits.py"), "check", path],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        emit({"decision": "block", "reason": result.stderr.strip()})


def load_state() -> dict[str, Any]:
    try:
        data: dict[str, Any] = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data.setdefault("passed", {})
    data.setdefault("blocks", {})
    return data


def fingerprint(watch: list[str]) -> str | None:
    """Отпечаток незакоммиченных изменений в путях проверки; None — их нет."""
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args, "--", *watch], cwd=ROOT,
            capture_output=True, text=True, check=False,
        ).stdout

    diff = git("diff", "HEAD")
    untracked = git("ls-files", "--others", "--exclude-standard").split()
    if not diff and not untracked:
        return None
    digest = hashlib.sha256(diff.encode())
    for rel in sorted(untracked):
        digest.update(rel.encode())
        try:
            digest.update((ROOT / rel).read_bytes())
        except OSError:
            pass
    return digest.hexdigest()


def on_stop(event: dict[str, Any]) -> None:
    state = load_state()
    session = event.get("session_id", "")
    failures = []
    for name, check in CONFIG["checks"].items():
        mark = fingerprint(check["watch"])
        if mark is None or state["passed"].get(name) == mark:
            continue
        result = subprocess.run(
            ["bash", "-c", check["command"]], cwd=ROOT / check["cwd"],
            capture_output=True, text=True, check=False,
        )
        if result.returncode == 0:
            state["passed"][name] = mark
            continue
        output = (result.stdout + result.stderr).strip().splitlines()
        failures.append(f"✗ {check['title']}\n" + "\n".join(output[-OUTPUT_TAIL:]))

    key = session or "_"
    if not failures:
        state["blocks"].pop(key, None)
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        return
    state["blocks"][key] = state["blocks"].get(key, 0) + 1
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    report = "\n\n".join(failures)
    if state["blocks"][key] > MAX_STOP_BLOCKS:
        emit({"systemMessage": f"Итоговые проверки не пройдены (повторы исчерпаны):\n{report}"})
        return
    emit({
        "decision": "block",
        "reason": "Итоговые проверки не пройдены — исправь и закончи заново:\n\n" + report,
    })


HANDLERS = {
    "prompt": on_prompt,
    "edit": on_edit,
    "bash": on_bash,
    "limit": on_limit,
    "stop": on_stop,
}


def main() -> None:
    if os.environ.get("SKILL_GATE_OFF") == "1" or len(sys.argv) != 2 or sys.argv[1] not in HANDLERS:
        return
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    HANDLERS[sys.argv[1]](event)


if __name__ == "__main__":
    main()
