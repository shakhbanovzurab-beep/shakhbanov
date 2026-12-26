"use client";

import { fill, formatInteger } from "@/features/payments/lib/money";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

const PILL =
  "lift flex cursor-pointer items-center justify-center rounded-full border border-[var(--color-divider)] bg-transparent px-4 py-3 text-[17px] font-bold tabular-nums transition-colors hover:bg-[var(--color-surface)] has-[:checked]:border-transparent has-[:checked]:bg-[var(--color-text)] has-[:checked]:text-[var(--color-bg)] has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-[var(--color-accent)]";
const FIELD =
  "w-full rounded-full border border-transparent bg-[var(--color-bg)] px-6 py-3.5 text-[16px] tabular-nums outline-none focus:border-[var(--color-accent)]";

type AmountPickerProps = {
  locale: Locale;
  presets: number[];
  min: number;
  max: number;
  /** Выбранная подсказка — или null, если введена своя сумма. */
  preset: number | null;
  custom: string;
  onPreset: (value: number) => void;
  onCustom: (value: string) => void;
};

/**
 * Выбор суммы: подсказки и своё число в одной плашке.
 *
 * Подсказки — настоящие радиокнопки внутри `fieldset`: стрелки, Tab и
 * экранные читалки работают без самодельной логики. Своя сумма снимает
 * выбор с подсказок, нажатие на подсказку очищает поле — двух сумм
 * одновременно форма не допускает.
 */
export function AmountPicker({
  locale,
  presets,
  min,
  max,
  preset,
  custom,
  onPreset,
  onCustom,
}: AmountPickerProps) {
  const t = getDictionary(locale);

  return (
    <fieldset className="m-0 min-w-0 border-0 p-0">
      <legend className="mb-3 p-0 text-[17px] font-semibold">{t.supportAmount}</legend>
      <div className="flex flex-col gap-3 rounded-[24px] border border-[var(--color-divider)] bg-[color-mix(in_oklab,var(--color-text)_5%,transparent)] p-3.5">
        <div className="grid grid-cols-4 gap-2.5 @max-[560px]/app:grid-cols-2">
          {presets.map((value) => (
            <label key={value} className={PILL}>
              <input
                type="radio"
                name="donation-preset"
                value={value}
                checked={preset === value}
                onChange={() => onPreset(value)}
                className="sr-only"
              />
              <span>{formatInteger(value, locale)} ₽</span>
            </label>
          ))}
        </div>
        <label htmlFor="donation-custom" className="sr-only">
          {t.supportCustom}
        </label>
        <input
          id="donation-custom"
          name="amount"
          inputMode="numeric"
          autoComplete="off"
          pattern="[0-9]*"
          placeholder={t.supportCustom}
          value={custom}
          onChange={(event) => onCustom(event.target.value.replace(/\D/g, "").slice(0, 7))}
          aria-describedby="donation-range"
          className={FIELD}
        />
        <p id="donation-range" className="m-0 px-1 text-[13px] opacity-64">
          {fill(t.supportRange, { min: formatInteger(min, locale), max: formatInteger(max, locale) })}
        </p>
      </div>
    </fieldset>
  );
}
