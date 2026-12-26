/**
 * Адрес админки.
 *
 * Разбор жил в двух местах — в `proxy.ts` и в серверном layout админки — и
 * места эти расходились. Layout не срезал завершающий слэш и понимал пустое
 * значение как путь `/`, из-за чего ссылки навигации собирались с двойным
 * слэшем, а proxy при том же значении закрывал прямой `/admin`, ничего не
 * открывая взамен. Значение одно, поэтому и разбор один.
 */

/** Внутренний путь, по которому лежат страницы админки. */
export const INTERNAL_ADMIN = "/admin";

/**
 * Секретный путь из окружения, приведённый к канонической форме.
 *
 * Пустое значение и одиночный слэш означают «не настроено»: тогда админка
 * живёт по своему обычному адресу, а скрывать нечего.
 */
export function adminPath(): string {
  const raw = (process.env.ADMIN_PATH ?? "").trim();
  if (raw === "" || raw === "/") return INTERNAL_ADMIN;
  const withSlash = raw.startsWith("/") ? raw : `/${raw}`;
  return withSlash.endsWith("/") ? withSlash.slice(0, -1) : withSlash;
}

/** Настроен ли отдельный секретный путь. */
export function isAdminHidden(): boolean {
  return adminPath() !== INTERNAL_ADMIN;
}
