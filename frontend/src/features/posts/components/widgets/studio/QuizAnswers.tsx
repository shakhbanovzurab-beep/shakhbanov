"use client";

import type { Locale } from "@/shared/api/types";

import { type Item, type Option, say } from "../../../lib/studio-lesson-model";
import { Ink } from "./Panel";
import type { Phase } from "./useQuiz";

type Answer<K extends Item["kind"]> = {
  readonly item: Extract<Item, { kind: K }>;
  readonly locale: Locale;
  readonly phase: Phase;
  readonly picked: ReadonlySet<string>;
};

const optionClass = (o: Option, picked: ReadonlySet<string>, phase: Phase): string => {
  const on = picked.has(o.id);
  if (phase === "asking") return on ? "sw-opt sw-opt-on" : "sw-opt";
  if (o.correct) return "sw-opt sw-opt-right";
  return on ? "sw-opt sw-opt-wrong" : "sw-opt";
};

/** Один верный вариант: щелчок и есть ответ. */
export function ChoiceAnswer({
  item,
  locale,
  phase,
  picked,
  onPick,
}: Answer<"choice"> & { readonly onPick: (id: string, ok: boolean) => void }) {
  return (
    <div className="sw-opts">
      {item.options.map((o) => (
        <button
          key={o.id}
          type="button"
          className={optionClass(o, picked, phase)}
          disabled={phase === "right"}
          onClick={() => onPick(o.id, o.correct)}
        >
          <Ink text={say(o.label, locale)} />
        </button>
      ))}
    </div>
  );
}

/** Несколько верных: щелчок отмечает вариант, ответ — по кнопке. */
export function MultiAnswer({
  item,
  locale,
  phase,
  picked,
  onToggle,
}: Answer<"multi"> & { readonly onToggle: (id: string) => void }) {
  return (
    <div className="sw-opts">
      {item.options.map((o) => (
        <button
          key={o.id}
          type="button"
          className={optionClass(o, picked, phase)}
          disabled={phase === "right"}
          onClick={() => (phase === "right" ? undefined : onToggle(o.id))}
        >
          <Ink text={say(o.label, locale)} />
        </button>
      ))}
    </div>
  );
}

/** Числовой ответ: по полю на каждое значение. */
export function NumberAnswer({
  item,
  locale,
  phase,
  typed,
  onType,
}: Omit<Answer<"number">, "picked"> & {
  readonly typed: readonly string[];
  readonly onType: (i: number, value: string) => void;
}) {
  return (
    <div className="sw-slots">
      {item.slots.map((slot, i) => (
        <label key={say(slot.label, locale)} className="sw-slot">
          <span>{say(slot.label, locale)}</span>
          <input
            type="text"
            inputMode="numeric"
            className="sw-input"
            value={typed[i] ?? ""}
            disabled={phase === "right"}
            onChange={(e) => onType(i, e.target.value)}
          />
        </label>
      ))}
    </div>
  );
}

/** Записка Лёвы: щелчок по утверждению, которое считают враньём. */
export function SpotAnswer({
  item,
  locale,
  phase,
  picked,
  onPick,
}: Answer<"spot"> & { readonly onPick: (id: string, ok: boolean) => void }) {
  return (
    <div className="sw-claims">
      {item.claims.map((claim) => (
        <button
          key={claim.text.ru}
          type="button"
          className={
            phase === "asking"
              ? "sw-claim"
              : claim.bad
                ? "sw-claim sw-claim-bad"
                : picked.has(claim.text.ru)
                  ? "sw-claim sw-claim-miss"
                  : "sw-claim"
          }
          disabled={phase === "right"}
          onClick={() => onPick(claim.text.ru, claim.bad)}
        >
          <Ink text={say(claim.text, locale)} />
        </button>
      ))}
    </div>
  );
}
