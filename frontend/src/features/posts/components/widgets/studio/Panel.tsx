"use client";

import type { CSSProperties, ReactNode } from "react";

import type { Locale } from "@/shared/api/types";

import { num } from "../../../lib/vectors";

/**
 * Обвязка блоков урока: рамка, приборная строка, реплики студии и разбор.
 *
 * Счётчики координат здесь не для симметрии с перетаскиванием. Мышь — не
 * единственный способ читать урок: без кнопок блоки были бы непроходимы с
 * клавиатуры и в озвучке. Кнопка меняет то же состояние, что и перетаскивание,
 * так что вторая реализация ничего не дублирует.
 */

export function Frame({ children }: { readonly children: ReactNode }) {
  return <div className="sw">{children}</div>;
}

export function Bar({ children }: { readonly children: ReactNode }) {
  return <div className="sw-bar">{children}</div>;
}

export function Row({ children }: { readonly children: ReactNode }) {
  return <div className="sw-row">{children}</div>;
}

/** Реплика Риты — монтажёра, которая и ведёт читателя по студии. */
export function Rita({ locale, children }: { readonly locale: Locale; readonly children: ReactNode }) {
  return (
    <p className="sw-said">
      <span className="sw-said-who">{locale === "en" ? "Rita" : "Рита"}</span>
      <span>{children}</span>
    </p>
  );
}

export type NoteTone = "good" | "bad" | "plain";

export function Note({ tone, children }: { readonly tone: NoteTone; readonly children: ReactNode }) {
  return (
    <p className={`sw-note sw-note-${tone}`} role="status">
      {children}
    </p>
  );
}

type ButtonProps = {
  readonly onClick: () => void;
  readonly children: ReactNode;
  readonly kind?: "solid" | "plain";
  readonly disabled?: boolean;
};

export function Button({ onClick, children, kind = "plain", disabled = false }: ButtonProps) {
  return (
    <button
      type="button"
      className={kind === "solid" ? "sw-btn sw-btn-solid" : "sw-btn"}
      onClick={onClick}
      disabled={disabled}
    >
      {children}
    </button>
  );
}

type StepperProps = {
  readonly label: string;
  readonly value: number;
  readonly min: number;
  readonly max: number;
  readonly onChange: (next: number) => void;
};

/** Счётчик одной координаты: подпись, минус, значение, плюс. */
export function Stepper({ label, value, min, max, onChange }: StepperProps) {
  return (
    <div className="sw-stepper">
      <span className="sw-stepper-name">{label}</span>
      <div className="sw-stepper-row">
        <button
          type="button"
          className="sw-round"
          onClick={() => onChange(value - 1)}
          disabled={value <= min}
          aria-label={`${label} −1`}
        >
          −
        </button>
        <output className="sw-stepper-value">{num(value)}</output>
        <button
          type="button"
          className="sw-round"
          onClick={() => onChange(value + 1)}
          disabled={value >= max}
          aria-label={`${label} +1`}
        >
          +
        </button>
      </div>
    </div>
  );
}

type ReadoutProps = { readonly label: string; readonly value: string; readonly strong?: boolean };

/** Строка приборной панели: подпись слева, число справа. */
export function Readout({ label, value, strong = false }: ReadoutProps) {
  return (
    <div className={strong ? "sw-readout sw-readout-key" : "sw-readout"}>
      <span>{label}</span>
      <b>{value}</b>
    </div>
  );
}

/**
 * Полоска пройденного: сколько заданий блока уже закрыто.
 *
 * Деления рисует градиент, а не набор узлов. У делений нет собственной
 * личности — только порядковый номер, — и список из них пришлось бы держать
 * на ключах по индексу, то есть на единственном, что здесь и так меняется.
 */
export function Track({ done, total, label }: { readonly done: number; readonly total: number; readonly label: string }) {
  const filled = total === 0 ? 0 : Math.min(Math.max(done, 0), total) / total;
  return (
    <div
      className="sw-track"
      role="img"
      aria-label={`${label}: ${done} / ${total}`}
      style={{ "--sw-track-steps": total, "--sw-track-done": filled } as CSSProperties}
    />
  );
}

/**
 * Текст задания с вектором внутри.
 *
 * Обозначение вектора — буквы под чертой, и в уроке о векторах эта черта не
 * украшение: `AB` и `~AB~` значат разное. Тащить ради неё KaTeX в клиентский
 * чанк не стоит — на месте формул в заданиях стоят имена, числа и корни, а не
 * выкладки, и черта рисуется одним свойством CSS.
 */
export function Ink({ text }: { readonly text: string }) {
  if (!text.includes("~")) return <>{text}</>;

  // Ключом служит место куска в строке: у одинаковых слов оно разное, а при
  // правке текста кусок со своим местом и уезжает.
  const parts: { at: number; body: string; bar: boolean }[] = [];
  let at = 0;
  for (const [i, body] of text.split("~").entries()) {
    parts.push({ at, body, bar: i % 2 === 1 });
    at += body.length + 1;
  }

  return (
    <>
      {parts.map((part) => (
        <span key={part.at} className={part.bar ? "sw-vec" : undefined}>
          {part.body}
        </span>
      ))}
    </>
  );
}
