import type { KeyboardEvent } from "react";

/** Правка кода с клавиатуры: отступы, перевод строки с отступом, парные скобки и кавычки. */

/** Отступ одного уровня. Четыре пробела — и в Python, и в наших примерах SQL. */
const INDENT = "    ";

/** Символы, после которых следующая строка уходит на уровень вправо. */
const OPENERS = /[:([{]\s*$/;

/** Пары, которые дописываются автоматически. */
const PAIRS: Record<string, string> = { "(": ")", "[": "]", "{": "}", "'": "'", '"': '"' };

/** Их закрывающие половины: набранные поверх дописанных, они перешагиваются. */
const CLOSERS = new Set(Object.values(PAIRS));

/**
 * Применяет к тексту правку по нажатой клавише.
 *
 * Клавиши подсказок и запуска разбирает редактор раньше; сюда доходит то, что
 * меняет сам текст. Отменённое действие браузера заменяется вызовом
 * `replace` — с той кареткой, которую ждёт читатель.
 */
export function editWithKey(
  event: KeyboardEvent<HTMLTextAreaElement>,
  value: string,
  readOnly: boolean,
  replace: (from: number, to: number, insert: string, at: number) => void,
): void {
  const element = event.currentTarget;
  const { selectionStart: start, selectionEnd: end } = element;

  if (event.key === "Tab") {
    event.preventDefault();
    const lineStart = value.lastIndexOf("\n", start - 1) + 1;

    if (event.shiftKey) {
      // Сдвиг влево снимает ровно один уровень, если он есть.
      const line = value.slice(lineStart, start);
      const width = /^ {1,4}/.exec(line)?.[0].length ?? 0;
      if (width === 0) return;
      replace(lineStart, lineStart + width, "", start - width);
      return;
    }
    replace(start, end, INDENT, start + INDENT.length);
    return;
  }

  if (event.key === "Enter") {
    event.preventDefault();
    const lineStart = value.lastIndexOf("\n", start - 1) + 1;
    const line = value.slice(lineStart, start);
    const indent = /^\s*/.exec(line)?.[0] ?? "";
    const deeper = OPENERS.test(line) ? INDENT : "";
    const insert = `\n${indent}${deeper}`;
    replace(start, end, insert, start + insert.length);
    return;
  }

  // Закрывающая скобка, набранная поверх такой же дописанной, не
  // удваивается, а перешагивается — как в любом редакторе кода.
  if (start === end && !readOnly && value[start] === event.key && CLOSERS.has(event.key)) {
    event.preventDefault();
    element.setSelectionRange(start + 1, start + 1);
    return;
  }

  // Закрывающая скобка дописывается сама — но только когда ничего не
  // выделено: иначе выделенный фрагмент пропал бы под одним символом.
  if (PAIRS[event.key] && start === end && !readOnly) {
    const next = value[start];
    if (next === undefined || /[\s)\]},.;]/.test(next)) {
      event.preventDefault();
      replace(start, end, event.key + PAIRS[event.key], start + 1);
    }
    return;
  }

  // Backspace внутри только что созданной пары убирает её целиком.
  if (event.key === "Backspace" && start === end && start > 0) {
    const before = value[start - 1];
    const after = value[start];
    if (PAIRS[before] === after) {
      event.preventDefault();
      replace(start - 1, start + 1, "", start - 1);
    }
  }
}
