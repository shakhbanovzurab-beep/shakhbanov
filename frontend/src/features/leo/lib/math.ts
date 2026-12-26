/**
 * Разбор формул в тексте.
 *
 * Формулы приходят с разных сторон и в разных обёртках: модель пишет их
 * долларами, читатель вставляет привычный ему LaTeX (`\(…\)`, `\[…\]`), из
 * редактора с MathJax приезжает то же самое. Смысл у всех записей один,
 * поэтому текст сначала режется на куски «проза / формула», а оформлением
 * каждого куска занимается уже вызывающий.
 *
 * Формулы разбираются до строчной разметки markdown: внутри TeX `*`, `_` и
 * `~` — часть записи, и звёздочка из `a^*` не должна открывать курсив.
 * Исключение — инлайн-код: `` `$…$` `` в тексте объясняет саму разметку, и
 * доллары внутри обратных кавычек остаются буквами.
 */

export type Segment =
  | { kind: "text"; text: string }
  | { kind: "math"; latex: string; display: boolean };

/** Парные обёртки формул. Проверяются в этом порядке: `$$` длиннее `$`. */
const PAIRS = [
  { open: "$$", close: "$$", display: true, multiline: true },
  { open: "\\[", close: "\\]", display: true, multiline: true },
  { open: "\\(", close: "\\)", display: false, multiline: false },
] as const;

/** Признаки TeX: с ними запись считается формулой даже с пробелами по краям. */
const TEX_HINT = /[\\^_{}]/;

/** Пробел у края записи без признаков TeX — примета цены, а не формулы. */
const LOOSE_EDGE = /^\s|\s$/;

/** Режет текст на прозу и формулы. Ничего не теряет: неразобранное — проза. */
export function splitMath(source: string): Segment[] {
  const segments: Segment[] = [];
  let plain = "";
  let index = 0;

  const flush = (): void => {
    if (plain) segments.push({ kind: "text", text: plain });
    plain = "";
  };

  while (index < source.length) {
    const char = source[index];

    // Экранированный доллар — знак валюты, а не начало формулы.
    if (char === "\\" && source[index + 1] === "$") {
      plain += "$";
      index += 2;
      continue;
    }

    if (char === "`") {
      const closing = source.indexOf("`", index + 1);
      const span = closing < 0 ? null : source.slice(index, closing + 1);
      if (span !== null && !span.includes("\n")) {
        plain += span;
        index += span.length;
        continue;
      }
    }

    const pair = PAIRS.find((item) => source.startsWith(item.open, index));
    if (pair) {
      const start = index + pair.open.length;
      const end = source.indexOf(pair.close, start);
      const body = end < 0 ? null : source.slice(start, end);
      if (body !== null && body.trim() && (pair.multiline || !body.includes("\n"))) {
        flush();
        segments.push({ kind: "math", latex: body.trim(), display: pair.display });
        index = end + pair.close.length;
        continue;
      }
    }

    if (char === "$") {
      const body = inlineBody(source, index);
      if (body !== null) {
        flush();
        segments.push({ kind: "math", latex: body.trim(), display: false });
        index += body.length + 2;
        continue;
      }
    }

    plain += char;
    index += 1;
  }

  flush();
  return segments;
}

/**
 * Содержимое формулы, открытой одиночным `$`, или `null`.
 *
 * Закрывающий доллар ищется в той же строке: перенос внутри `$…$` означает,
 * что доллары не парные, а просто встретились в тексте дважды.
 */
function inlineBody(source: string, start: number): string | null {
  for (let cursor = start + 1; cursor < source.length; cursor += 1) {
    const char = source[cursor];
    if (char === "\n") return null;
    // Экранированный символ пропускается целиком: `\$` внутри формулы не
    // закрывает её.
    if (char === "\\") {
      cursor += 1;
      continue;
    }
    if (char !== "$") continue;

    const body = source.slice(start + 1, cursor);
    return isFormula(body) ? body : null;
  }
  return null;
}

/**
 * Похоже ли содержимое на формулу.
 *
 * Признаки TeX решают дело сразу. Без них формулой считается только плотная
 * запись без пробелов по краям — иначе «цена 5$ и 10$» превратилась бы в
 * формулу «и 10».
 */
function isFormula(body: string): boolean {
  if (!body.trim()) return false;
  return TEX_HINT.test(body) || !LOOSE_EDGE.test(body);
}
