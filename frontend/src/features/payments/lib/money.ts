import type { Locale } from "@/shared/api/types";

// Форматтеры строятся один раз на язык: `Intl` дорог в создании, а суммы
// рисуются в каждой строке истории и каждой карточке.
const INTEGER = { ru: new Intl.NumberFormat("ru-RU"), en: new Intl.NumberFormat("en-US") };
const MONEY = {
  ru: new Intl.NumberFormat("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
  en: new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
};
const SIZE = {
  ru: new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 }),
  en: new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 }),
};

/** Целое число с разрядами: «1 500». */
export function formatInteger(value: number, locale: Locale): string {
  return INTEGER[locale].format(value);
}

/** Дата платежа: «12 окт. 2026 г.». */
export const PAYMENT_DATE = {
  ru: new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short", year: "numeric" }),
  en: new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" }),
};

/**
 * Сумма для человека из копеек: «1 500» или «99,50». Без знака валюты —
 * его ставит строка словаря, чтобы порядок «число ₽» был везде одинаков.
 */
export function formatRub(kopecks: number, locale: Locale): string {
  const rubles = kopecks / 100;
  return Number.isInteger(rubles) ? INTEGER[locale].format(rubles) : MONEY[locale].format(rubles);
}

/** Размер файла: «840 КБ», «12,4 МБ». */
export function formatSize(bytes: number, locale: Locale): string {
  const units = locale === "en" ? ["B", "KB", "MB", "GB"] : ["Б", "КБ", "МБ", "ГБ"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  const number = value >= 10 || unit === 0 ? INTEGER[locale].format(Math.round(value)) : SIZE[locale].format(value);
  return `${number} ${units[unit]}`;
}

/** Подставляет значения в строку словаря: `{amount}` → `1 500`. */
export function fill(template: string, values: Record<string, string>): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) => values[key] ?? match);
}
