import "server-only";

import { headers } from "next/headers";

import type { Locale } from "@/shared/api/types";
import { DEFAULT_LOCALE, IS_MULTILINGUAL } from "@/shared/lib/locales";

const LOCALE_HEADER = "x-locale";

/**
 * Определяет язык читателя по адресу страницы.
 *
 * Русская версия живёт в корне, английская — под `/en`; префикс приходит
 * заголовком от middleware. Другого источника нет намеренно: раньше при
 * отсутствии префикса язык брался из Accept-Language, и один и тот же `/`
 * отдавал то русскую, то английскую страницу. Это ломало canonical и
 * hreflang, а читателю с английским браузером делало русскую версию
 * недостижимой — переключатель вёл на `/`, где снова включался английский.
 *
 * Пока язык один, заголовок не читается вовсе. `headers()` — динамический API
 * App Router: любой маршрут, который его вызывает, выпадает из полного кэша
 * страницы, и объявленный на маршруте `revalidate` перестаёт что-либо значить.
 * Так весь сайт отдавался с `Cache-Control: no-store` — каждый запрос читателя
 * и краулера заново рендерил дерево, а CDN не мог держать ни одной страницы.
 * Одна включённая локаль означает, что читать нечего: ответ известен заранее.
 */
export async function resolveLocale(): Promise<Locale> {
  if (!IS_MULTILINGUAL) return DEFAULT_LOCALE;

  const headerStore = await headers();
  return headerStore.get(LOCALE_HEADER) === "en" ? "en" : DEFAULT_LOCALE;
}

export { LOCALE_HEADER };
