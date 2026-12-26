"use client";

import type { Suggestion, SuggestionKind } from "../../lib/complete";
import { chromeText } from "../../lib/chrome-text";

/**
 * Список подсказок под кареткой.
 *
 * Рисуется поверх редактора, а не в потоке: список, раздвигающий текст,
 * сбивал бы позицию каретки на каждом нажатии. Позиция считается по строке и
 * колонке — шрифт редактора моноширинный, и этого достаточно; измерять
 * каретку иначе пришлось бы через невидимую копию всего текста.
 *
 * Управление — то же, что везде: стрелки, Enter или Tab вставляют, Escape
 * закрывает. Мышь тоже работает, но выбор её не переносит: читатель, ведущий
 * курсор к списку, не должен терять то, что подсвечено клавиатурой.
 */

/** Значок вида подсказки. Одна буква вместо иконки: список и так плотный. */
const MARK: Record<SuggestionKind, string> = {
  column: "К",
  table: "Т",
  alias: "П",
  keyword: "•",
  name: "И",
  module: "М",
};

const TONE: Record<SuggestionKind, string> = {
  column: "text-[var(--color-accent)]",
  table: "text-[var(--color-accent)]",
  alias: "opacity-70",
  keyword: "opacity-45",
  name: "opacity-70",
  module: "opacity-70",
};

export type SuggestionsProps = {
  items: Suggestion[];
  active: number;
  /** Строка и колонка каретки, в символах. */
  at: { line: number; column: number };
  /** Метрики редактора в пикселях: без них позицию не посчитать. */
  metrics: { lineHeight: number; charWidth: number };
  onPick: (item: Suggestion) => void;
  labelledBy: string;
};

export function Suggestions({
  items,
  active,
  at,
  metrics,
  onPick,
  labelledBy,
}: SuggestionsProps) {
  if (items.length === 0) return null;

  return (
    <ul
      id={labelledBy}
      role="listbox"
      aria-label={chromeText().suggestions}
      className="lab-suggest absolute z-30 max-h-56 min-w-56 overflow-auto rounded-md border border-[var(--color-divider)] bg-[var(--color-bg)] py-1 shadow-lg"
      style={{
        // Строкой ниже каретки: список под текстом, а не поверх него.
        top: (at.line + 1) * metrics.lineHeight + 4,
        left: at.column * metrics.charWidth,
      }}
    >
      {items.map((item, index) => (
        <li key={`${item.kind}:${item.label}`}>
          <button
            type="button"
            role="option"
            aria-selected={index === active}
            // Выбор мышью не должен уводить фокус из поля ввода: иначе
            // каретка теряется, и вставлять становится некуда.
            onMouseDown={(event) => {
              event.preventDefault();
              onPick(item);
            }}
            className={`flex w-full items-baseline gap-2 px-2.5 py-1 text-left ${
              index === active ? "bg-[var(--color-surface)]" : ""
            }`}
          >
            <span className={`w-3 flex-none text-[11px] ${TONE[item.kind]}`}>
              {MARK[item.kind]}
            </span>
            <span className="truncate">{item.label}</span>
            {item.detail === undefined ? null : (
              <span className="ml-auto truncate pl-3 text-[11px] opacity-45">{item.detail}</span>
            )}
          </button>
        </li>
      ))}
    </ul>
  );
}
