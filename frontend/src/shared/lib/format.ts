import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

const NUMBER_FORMATTERS: Record<Locale, Intl.NumberFormat> = {
  ru: new Intl.NumberFormat("ru-RU"),
  en: new Intl.NumberFormat("en-GB"),
};

const DATE_FORMATTERS: Record<Locale, Intl.DateTimeFormat> = {
  ru: new Intl.DateTimeFormat("ru-RU", { day: "2-digit", month: "2-digit", year: "2-digit" }),
  en: new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric" }),
};

/**
 * Дата со временем: у уведомлений и сессий «вчера» без часа бесполезно.
 *
 * Формат берётся из локали браузера читателя, а часовой пояс — из его
 * системы: `Intl` делает это сам. Показывать серверный UTC значило бы врать
 * всем, кто живёт не в Гринвиче.
 */
const DATE_TIME_FORMATTERS: Record<Locale, Intl.DateTimeFormat> = {
  ru: new Intl.DateTimeFormat("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }),
  en: new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }),
};

/** Число с разделителями разрядов под язык читателя. */
export function formatNumber(value: number, locale: Locale): string {
  return NUMBER_FORMATTERS[locale].format(value);
}

/** Дата в коротком формате; пустая строка, если даты нет. */
export function formatDate(value: string | null, locale: Locale): string {
  if (!value) return "";
  return DATE_FORMATTERS[locale].format(new Date(value));
}

/** Дата со временем; пустая строка, если даты нет. */
export function formatDateTime(value: string | null, locale: Locale): string {
  if (!value) return "";
  return DATE_TIME_FORMATTERS[locale].format(new Date(value));
}

/** Время чтения с подписью на нужном языке. */
export function formatReadingTime(minutes: number, locale: Locale): string {
  return `${minutes} ${locale === "en" ? "min" : "мин"}`;
}

// Русскому счётному обороту нужен падеж по числу, английскому — только
// единственное и множественное. Категорию определяет Intl, слова — словарь.
const PLURAL_RULES: Record<Locale, Intl.PluralRules> = {
  ru: new Intl.PluralRules("ru-RU"),
  en: new Intl.PluralRules("en-GB"),
};

/** Число просмотров вместе с подписью: «1 просмотр», «2 просмотра», «5 просмотров». */
export function formatViews(count: number, locale: Locale): string {
  const t = getDictionary(locale);
  const category = PLURAL_RULES[locale].select(count);
  const word = category === "one" ? t.viewsOne : category === "few" ? t.viewsFew : t.views;
  return `${formatNumber(count, locale)} ${word}`;
}

const SIZE_UNITS: Record<Locale, { kb: string; mb: string }> = {
  ru: { kb: "КБ", mb: "МБ" },
  en: { kb: "KB", mb: "MB" },
};

/** Человеческий размер файла: «1.4 МБ», «12 KB». */
export function formatFileSize(bytes: number, locale: Locale): string {
  const units = SIZE_UNITS[locale];
  return bytes > 1_048_576
    ? `${(bytes / 1_048_576).toFixed(1)} ${units.mb}`
    : `${Math.max(1, Math.round(bytes / 1024))} ${units.kb}`;
}

// Формат фиксирован и в UTC: без явной зоны сервер и клиент дали бы разные
// строки, и React сообщил бы о расхождении при гидратации.
const UTC_DATE_FORMATTERS: Record<Locale, Intl.DateTimeFormat> = {
  ru: new Intl.DateTimeFormat("ru-RU", { day: "2-digit", month: "2-digit", year: "2-digit", timeZone: "UTC" }),
  en: new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" }),
};

/** Дата в UTC под язык читателя — для того, что рисуется и сервером, и браузером. */
export function formatUtcDate(value: string, locale: Locale): string {
  return UTC_DATE_FORMATTERS[locale].format(new Date(value));
}
