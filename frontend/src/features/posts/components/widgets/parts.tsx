"use client";

import type { ReactNode } from "react";

/**
 * Общие части интерактивных блоков о метриках.
 *
 * Четыре доски статьи устроены одинаково: сцена сверху, ручки под ней,
 * табло значений и вывод строкой. Складывать это в каждой доске заново
 * означало бы четыре слегка разных отступа и четыре слегка разных подписи
 * там, где читатель ждёт одного и того же.
 */

/** Рамка блока: сцена, ручки, табло и вывод в оговоренном порядке. */
export function Board({ children }: { children: ReactNode }) {
  return <figure className="mtb">{children}</figure>;
}

/** Сцена: рисунок, матрица или список — то, на что читатель смотрит. */
export function Stage({ children }: { children: ReactNode }) {
  return <div className="mtb-stage">{children}</div>;
}

/** Полка с ручками. */
export function Controls({ children }: { children: ReactNode }) {
  return <div className="mtb-controls">{children}</div>;
}

/** Табло пересчитанных значений. */
export function Readout({ children }: { children: ReactNode }) {
  return <dl className="mtb-readout">{children}</dl>;
}

/**
 * Одна ячейка табло.
 *
 * `hint` попадает в `title` и в подпись под значением: у метрики, показанной
 * одним числом, формула должна быть на расстоянии взгляда, иначе читатель
 * запоминает число, а не то, из чего оно вышло.
 */
export function Cell({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: "warn" | "lead";
}) {
  return (
    <div className="mtb-cell" data-tone={tone}>
      <dt>{label}</dt>
      <dd>{value}</dd>
      {hint === undefined ? null : <p className="mtb-hint">{hint}</p>}
    </div>
  );
}

/** Ползунок с подписанным текущим значением. */
export function Slider({
  id,
  label,
  value,
  display,
  min,
  max,
  step,
  onChange,
}: {
  id: string;
  label: string;
  value: number;
  display: string;
  min: number;
  max: number;
  step: number;
  onChange: (value: number) => void;
}) {
  return (
    <p className="mtb-field">
      <label htmlFor={id}>
        {label}: <strong>{display}</strong>
      </label>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </p>
  );
}

/** Ряд кнопок-заготовок: готовая ситуация одним нажатием. */
export function Presets<T extends string>({
  label,
  options,
  active,
  onPick,
}: {
  label: string;
  options: readonly { readonly id: T; readonly title: string }[];
  active: T | null;
  onPick: (id: T) => void;
}) {
  return (
    <div className="mtb-presets">
      <span className="mtb-presets-label">{label}</span>
      {options.map((option) => (
        <button
          key={option.id}
          type="button"
          aria-pressed={option.id === active}
          onClick={() => onPick(option.id)}
        >
          {option.title}
        </button>
      ))}
    </div>
  );
}

/**
 * Вывод под табло: что именно читатель только что увидел.
 *
 * `role="status"` не случаен. Ручку крутят глазами на сцене, а меняется
 * заодно и эта строка; без объявления она проходит мимо тех, кто читает
 * страницу с экранным диктором, то есть мимо тех, для кого сцена и так
 * бесполезна.
 */
export function Verdict({ children, tone }: { children: ReactNode; tone?: "warn" | "good" }) {
  return (
    <figcaption className="mtb-verdict" data-tone={tone} role="status">
      {children}
    </figcaption>
  );
}
