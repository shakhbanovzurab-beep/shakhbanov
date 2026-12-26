import type { Locale } from "@/shared/api/types";

/**
 * Языки, на которых сайт существует.
 *
 * Локаль включается только когда для неё есть переводы. Английский префикс
 * жил в маршрутах раньше английского контента: `/en/category/python` отдавал
 * русский текст под заголовком `PYTHON`, объявлял себя канонической
 * английской версией и попадал в карту сайта. Для поисковика это не «сайт с
 * переводом», а русский документ, выдающий себя за английский, — и вдвое
 * больший обход ради нулевого содержания.
 *
 * Значение читается из окружения на сборке: добавление языка — деплойное
 * решение, а не переключатель времени выполнения.
 */
const RAW = process.env.NEXT_PUBLIC_ENABLED_LOCALES ?? "ru";

const KNOWN: readonly Locale[] = ["ru", "en"];

function parse(raw: string): readonly Locale[] {
  const parsed = raw
    .split(",")
    // Скобки и кавычки срезаются намеренно: список языков задаётся одной
    // настройкой на весь стенд, а бэкенд читает её как JSON-массив
    // (`["ru","en"]`) — так же, как остальные составные настройки. Две
    // переменные под одно и то же понятие разъехались бы в первый же день:
    // API знал бы про два языка, фронт про один.
    .map((item) => item.replace(/[[\]"']/g, "").trim().toLowerCase())
    .filter((item): item is Locale => (KNOWN as readonly string[]).includes(item));
  // Пустой или мусорный список — это ошибка конфигурации, а не запрет на
  // работу сайта: русская версия существует всегда.
  return parsed.length > 0 ? parsed : ["ru"];
}

export const ENABLED_LOCALES: readonly Locale[] = parse(RAW);

/** Язык по умолчанию: он же язык корня сайта. */
export const DEFAULT_LOCALE: Locale = ENABLED_LOCALES[0] ?? "ru";

/** Существует ли на сайте больше одного языка. */
export const IS_MULTILINGUAL = ENABLED_LOCALES.length > 1;
