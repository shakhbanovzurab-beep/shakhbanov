import "server-only";

import type { Locale } from "@/shared/api/types";
import { resolveLocale } from "@/shared/lib/locale";

/**
 * Оставляет только материалы на языке страницы (D-05, T-63).
 *
 * API уже не подставляет версию другого языка, но страница не полагается на
 * это одна: английская лента, получившая русскую карточку, вывела бы русский
 * заголовок и ссылку на русский адрес под `/en` — ровно тот дубль и ложный
 * сигнал языка, ради которого языки разделены. Фильтр стоит на границе с
 * API, поэтому до разметки чужой язык не доезжает ни через один список.
 */
export async function keepLocale<T>(items: readonly T[], localeOf: (item: T) => Locale): Promise<T[]> {
  const locale = await resolveLocale();
  return items.filter((item) => localeOf(item) === locale);
}

/** Материал на языке страницы или null — версия другого языка не показывается. */
export async function ownLocale<T extends { locale: Locale }>(item: T | null): Promise<T | null> {
  if (item === null) return null;
  return item.locale === (await resolveLocale()) ? item : null;
}
