#!/usr/bin/env python3
"""Метрики читаемости статьи в Markdown: объём, время чтения, абзацы, предложения.

Скрипт только меряет. Контракт файла (C-01, C-02, C-03, E-13, L-03, T-60)
проверяет код публикации — `publish_md --check`, и второй правды о нём здесь
нет намеренно. Пороги ниже — ориентиры из `references/editorial-standard.md`,
а не запреты: отчёт показывает, что посмотреть глазами.

    python3 text_metrics.py content/drafts/статья.md
    python3 text_metrics.py --json content/posts/rfm-analiz.md

Нужен только Python 3.10+, без зависимостей. Объём сверен с подсчётом сайта
на всех статьях `content/posts` (12.10.2026): расхождение от −10 до +2 %,
больше всего у статей с формулами в строке — сайт считает отрисованные формулы.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Final

# Сайт делит число слов на 180 (`_WORDS_PER_MINUTE` в app/shared/content.py).
WORDS_PER_MINUTE: Final = 180
# Абзац: ориентир — до 4 предложений и ~60 слов; дальше 90 — смотреть обязательно.
PARAGRAPH_WORDS_SOFT: Final = 60
PARAGRAPH_WORDS_HARD: Final = 90
PARAGRAPH_SENTENCES: Final = 4
# Предложение длиннее 30 слов — кандидат на разделение.
SENTENCE_WORDS_LONG: Final = 30
# Первый абзац раздела — единица цитирования (AI-2): 40–80 слов, после 120 — предупреждение.
OPENER_MIN: Final = 40
OPENER_MAX: Final = 80
OPENER_WARN: Final = 120
# Первый абзац статьи (C-03): гейт — 80 слов, цель — 40–60.
FIRST_TARGET_MAX: Final = 60
FIRST_GATE_MAX: Final = 80
# Подзаголовок примерно на каждые 300–400 слов.
SECTION_WORDS_NO_SUBHEADING: Final = 400
SECTION_LEVEL: Final = 2

_FRONT_MATTER: Final = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
_FENCE: Final = re.compile(r"^(```|~~~)[^\n]*\n.*?^\1[^\n]*$", re.MULTILINE | re.DOTALL)
# Блок Пуска (```python run) сайт рисует виджетом, и в объём его код не входит.
_RUN: Final = re.compile(r"(```|~~~)\w+\s+run\b")
_WIDGET: Final = re.compile(r"^:::.*?^:::[^\n]*$", re.MULTILINE | re.DOTALL)
_COMMENT: Final = re.compile(r"<!--.*?-->", re.DOTALL)
_MATH: Final = re.compile(r"\$\$.*?\$\$", re.DOTALL)
_LINK: Final = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_INLINE_MARK: Final = re.compile(r"[*_`]+")
_WORD: Final = re.compile(r"[^\W_](?:[\w'’\-.]*[^\W_])?")
_HEADING: Final = re.compile(r"^(#{1,6})\s+(.*)$")
_LIST_ITEM: Final = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
# Сайт делит текст по пробелам, и одиночное тире у него — тоже «слово».
_DASH: Final = re.compile(r"(?<=\s)[—–](?=\s)")
# Граница предложения: знак конца, пробел, затем заглавная, цифра или открывающая кавычка.
_SENTENCE_END: Final = re.compile(r"(?<=[.!?…])[»\")]*\s+(?=[«\"(\[]?[A-ZА-ЯЁ0-9])")
# Сокращения, после которых точка не заканчивает фразу.
_ABBREVIATIONS: Final = frozenset(
    (
        *("т", "е", "д", "п", "к", "др", "г", "гг", "см", "ср", "стр", "с", "рис"),
        *("им", "ул", "напр", "тыс", "млн", "млрд", "руб", "прим"),
        *("e", "g", "i", "vs", "etc", "mr", "mrs", "dr", "st", "no", "fig"),
    )
)
_NOT_PROSE: Final = ("#", "|", "!", "<", ">", "-", "*", "$$", "+")

# Формулы: цветовые роли темы и пояснения (references/editorial-standard.md, «Формулы»).
FORMULA_ROLES: Final = frozenset({"f-query", "f-near", "f-dist", "f-label"})
_ROLE: Final = re.compile(r"\\htmlClass\{([^}]*)\}")
# Пояснение без открывающей скобки символа после себя — в нём была «}».
_NOTE: Final = re.compile(r"\\htmlData\{note=([^}]*)\}(\{)?")
# `%` начинает комментарий TeX и ломает формулу; `{ } $ \` ломают разбор на сайте.
_NOTE_FORBIDDEN: Final = re.compile(r"[%{$\\]")
_TEX_COLOR: Final = re.compile(r"\\(?:color|textcolor|colorbox)\b")


@dataclass(slots=True)
class Section:
    """Раздел `##` со своей статистикой."""

    title: str
    line: int
    words: int = 0
    has_subheading: bool = False
    opener_words: int | None = None


@dataclass(slots=True)
class Report:
    """Итог измерения."""

    path: str
    words_text: int = 0
    words_code: int = 0
    dashes: int = 0
    html_comments: int = 0
    formulas: int = 0
    formulas_colored: int = 0
    formulas_noted: int = 0
    formula_issues: list[str] = field(default_factory=list)
    reading_minutes: int = 1
    first_paragraph_words: int | None = None
    paragraphs: int = 0
    paragraph_words_median: float = 0.0
    sentences: int = 0
    sentence_words_mean: float = 0.0
    long_paragraphs: list[str] = field(default_factory=list)
    long_sentences: list[str] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    paragraph_lengths: list[int] = field(default_factory=list, repr=False)
    sentence_lengths: list[int] = field(default_factory=list, repr=False)


def count_words(text: str) -> int:
    """Слова в тексте без разметки ссылок и выделений."""
    plain = _INLINE_MARK.sub("", _LINK.sub(r"\1", text))
    return len(_WORD.findall(plain))


def split_sentences(text: str) -> list[str]:
    """Режет абзац на предложения с поправкой на сокращения и инициалы."""
    plain = " ".join(_INLINE_MARK.sub("", _LINK.sub(r"\1", text)).split())
    result: list[str] = []
    for piece in _SENTENCE_END.split(plain):
        if result and _ends_with_abbreviation(result[-1]):
            result[-1] = f"{result[-1]} {piece}"
        else:
            result.append(piece)
    return [s for s in result if s.strip()]


def _ends_with_abbreviation(sentence: str) -> bool:
    tail = sentence.rstrip('»")').rstrip(".")
    last = tail.rsplit(maxsplit=1)[-1] if tail.split() else ""
    last = last.lstrip('«"(').lower()
    return last in _ABBREVIATIONS or (len(last) == 1 and last.isalpha())


def _blocks(body: str) -> list[tuple[int, str]]:
    """Блоки между пустыми строками с номером первой строки."""
    blocks: list[tuple[int, str]] = []
    current: list[str] = []
    start = 0
    for number, line in enumerate([*body.split("\n"), ""], start=1):
        if line.strip():
            start = start if current else number
            current.append(line)
        elif current:
            blocks.append((start, "\n".join(current).strip()))
            current = []
    return blocks


def _blank_out(pattern: re.Pattern[str], text: str) -> str:
    """Убирает совпадения, сохраняя число строк, чтобы номера строк не съехали."""
    return pattern.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def _is_paragraph(text: str) -> bool:
    return (
        not text.startswith(_NOT_PROSE)
        and not re.match(r"\d+\.\s", text)
        and not _LIST_ITEM.match(text)
    )


def _snippet(text: str, limit: int = 70) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else f"{flat[:limit]}…"


def _formulas(report: Report, body: str, offset: int) -> None:
    """Считает выносные формулы и ищет ошибки разметки ролей и пояснений."""
    for block in _MATH.finditer(body):
        report.formulas += 1
        report.formulas_colored += bool(_ROLE.search(block.group(0)))
        report.formulas_noted += bool(_NOTE.search(block.group(0)))
    for found in (*_ROLE.finditer(body), *_NOTE.finditer(body), *_TEX_COLOR.finditer(body)):
        line = body[: found.start()].count("\n") + 1 + offset
        text = found.group(0)
        if text.startswith("\\htmlClass") and found.group(1) not in FORMULA_ROLES:
            report.formula_issues.append(f"стр. {line}: класс {found.group(1)} — не роль темы")
        elif text.startswith("\\htmlData") and found.group(2) is None:
            report.formula_issues.append(f"стр. {line}: в пояснении «}}» — разбор сломан")
        elif text.startswith("\\htmlData") and _NOTE_FORBIDDEN.search(found.group(1)):
            report.formula_issues.append(
                f"стр. {line}: в пояснении запрещённый символ — {_snippet(found.group(1), 50)}"
            )
        elif not text.startswith(("\\htmlClass", "\\htmlData")):
            report.formula_issues.append(f"стр. {line}: {text} — цвет задаёт роль, а не TeX")


def _prepare(report: Report, source: str) -> tuple[str, int]:
    """Отделяет заголовок файла, считает код и убирает всё, что не проза."""
    front = _FRONT_MATTER.match(source)
    offset = source[: front.end()].count("\n") if front else 0
    body = source[front.end() :] if front else source
    fences = list(_FENCE.finditer(body))
    report.words_code = sum(count_words(m.group(0)) for m in fences if not _RUN.match(m.group(0)))
    report.dashes = len(_DASH.findall(_FENCE.sub("", body)))
    # Публикация оставляет комментарии в HTML страницы: заглушки сюда не доезжают.
    report.html_comments = len(_COMMENT.findall(_FENCE.sub("", body)))
    _formulas(report, _blank_out(_FENCE, body), offset)
    for pattern in (_FENCE, _WIDGET, _COMMENT, _MATH):
        body = _blank_out(pattern, body)
    return body, offset


def _heading(report: Report, level: int, title: str, line: int) -> None:
    if level == SECTION_LEVEL:
        report.sections.append(Section(title=title.strip(), line=line))
    elif level > SECTION_LEVEL and report.sections:
        report.sections[-1].has_subheading = True


def _paragraph(report: Report, text: str, words: int, line: int) -> None:
    if report.first_paragraph_words is None:
        # Как гейт C-03 в publish_md: слова по пробелам.
        report.first_paragraph_words = len(text.split())
    if report.sections and report.sections[-1].opener_words is None:
        report.sections[-1].opener_words = words
    sentences = split_sentences(text)
    report.paragraph_lengths.append(words)
    if words > PARAGRAPH_WORDS_SOFT or len(sentences) > PARAGRAPH_SENTENCES:
        mark = "!" if words > PARAGRAPH_WORDS_HARD else " "
        report.long_paragraphs.append(
            f"{mark} стр. {line}: {words} слов, {len(sentences)} предл. — {_snippet(text)}"
        )
    for sentence in sentences:
        length = count_words(sentence)
        report.sentence_lengths.append(length)
        if length > SENTENCE_WORDS_LONG:
            report.long_sentences.append(f"стр. {line}: {length} слов — {_snippet(sentence)}")


def measure(path: Path) -> Report:
    """Считает метрики файла."""
    report = Report(path=str(path))
    body, offset = _prepare(report, path.read_text(encoding="utf-8"))
    for start, text in _blocks(body):
        line = start + offset
        words = count_words(text)
        report.words_text += words
        heading = _HEADING.match(text)
        if heading:
            _heading(report, len(heading.group(1)), heading.group(2), line)
            continue
        if report.sections:
            report.sections[-1].words += words
        if _is_paragraph(text):
            _paragraph(report, text, words, line)

    lengths, sentences = report.paragraph_lengths, report.sentence_lengths
    report.paragraphs = len(lengths)
    report.paragraph_words_median = statistics.median(lengths) if lengths else 0.0
    report.sentences = len(sentences)
    report.sentence_words_mean = round(statistics.fmean(sentences), 1) if sentences else 0.0
    total = report.words_text + report.words_code + report.dashes
    report.reading_minutes = max(1, round(total / WORDS_PER_MINUTE))
    return report


def _first_note(words: int | None) -> str:
    if words is None:
        return "нет абзаца прозы"
    if words > FIRST_GATE_MAX:
        return f"{words} слов — превышает гейт C-03"
    if words > FIRST_TARGET_MAX:
        return f"{words} слов — длиннее цели 40–60"
    return f"{words} слов — в цели"


def _opener_note(words: int | None) -> str:
    if words is None:
        return "— (без прозы)"
    if words > OPENER_WARN:
        return f"{words} — длиннее {OPENER_WARN}, сократить"
    if words > OPENER_MAX or words < OPENER_MIN:
        return f"{words} — вне {OPENER_MIN}–{OPENER_MAX} (AI-2), посмотреть"
    return str(words)


def _section_line(section: Section) -> str:
    crowded = section.words > SECTION_WORDS_NO_SUBHEADING and not section.has_subheading
    note = f" · без ### длиннее {SECTION_WORDS_NO_SUBHEADING} слов" if crowded else ""
    return (
        f"  стр. {section.line} «{_snippet(section.title, 50)}»: {section.words} · "
        f"{_opener_note(section.opener_words)}{note}"
    )


def _comments_line(count: int) -> str:
    if not count:
        return "HTML-комментариев нет"
    return f"HTML-комментариев: {count} — убрать до content/posts, они попадут в HTML страницы"


def render(report: Report) -> str:
    """Отчёт для человека."""
    paragraphs_title = (
        f"Абзацы длиннее {PARAGRAPH_WORDS_SOFT} слов или {PARAGRAPH_SENTENCES} предложений"
        f" (! — длиннее {PARAGRAPH_WORDS_HARD}): {len(report.long_paragraphs)}"
    )
    lines = [
        f"Файл: {report.path}",
        f"Слов: {report.words_text} в тексте + {report.words_code} в коде",
        f"Время чтения: ≈{report.reading_minutes} мин ({WORDS_PER_MINUTE} слов/мин, как на сайте)",
        f"Первый абзац: {_first_note(report.first_paragraph_words)} (гейт — publish_md)",
        f"Абзацев прозы: {report.paragraphs}, медиана {report.paragraph_words_median:g} слов",
        f"Предложений: {report.sentences}, в среднем {report.sentence_words_mean:g} слов",
        _comments_line(report.html_comments),
        (
            f"Выносных формул: {report.formulas}, с цветовыми ролями {report.formulas_colored},"
            f" с пояснениями {report.formulas_noted}; ошибок разметки: {len(report.formula_issues)}"
        ),
        *[f"  {item}" for item in report.formula_issues],
        "",
        f"Разделы ## ({len(report.sections)}): слов · первый абзац",
        *[_section_line(section) for section in report.sections],
        "",
        paragraphs_title,
        *[f"  {item}" for item in report.long_paragraphs],
        f"Предложения длиннее {SENTENCE_WORDS_LONG} слов: {len(report.long_sentences)}",
        *[f"  {item}" for item in report.long_sentences],
        "",
        "Ориентиры, а не запреты: обоснованное отклонение остаётся.",
    ]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    """Точка входа командной строки."""
    parser = argparse.ArgumentParser(description="Метрики читаемости статьи в Markdown")
    parser.add_argument("path", type=Path, help="файл статьи")
    parser.add_argument("--json", action="store_true", help="вывести JSON")
    args = parser.parse_args(argv)
    path: Path = args.path
    if not path.is_file():
        sys.stderr.write(f"Нет файла: {path}\n")
        return 2
    report = measure(path)
    data = asdict(report)
    for internal in ("paragraph_lengths", "sentence_lengths"):
        data.pop(internal)
    output = json.dumps(data, ensure_ascii=False, indent=2) if args.json else render(report)
    sys.stdout.write(f"{output}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
