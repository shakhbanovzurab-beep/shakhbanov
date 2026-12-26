import type { Locale } from "@/shared/api/types";

export const EN_PREFIX = "/en";

/**
 * Строит адрес той же страницы на другом языке.
 *
 * Модуль намеренно не зависит от `next/headers`: им пользуется и переключатель
 * языка на клиенте, и серверный рендер.
 */
export function localizedPath(pathname: string, locale: Locale): string {
  const bare = pathname.startsWith(`${EN_PREFIX}/`)
    ? pathname.slice(EN_PREFIX.length)
    : pathname === EN_PREFIX
      ? "/"
      : pathname;

  if (locale !== "en") return bare;
  return bare === "/" ? EN_PREFIX : `${EN_PREFIX}${bare}`;
}

/**
 * Адрес входа с возвратом на страницу того же языка.
 *
 * И сама форма входа, и адрес возврата живут в языковой версии читателя:
 * гость с английской статьи, ушедший на вход, должен вернуться на английскую
 * статью, а не на русскую главную кабинета.
 */
export function loginPath(next: string, locale: Locale): string {
  return localizedPath(`/auth?next=${encodeURIComponent(localizedPath(next, locale))}`, locale);
}
