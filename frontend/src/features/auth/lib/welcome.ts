import { hardNavigate } from "@/features/auth/lib/navigate";

/**
 * Метка «аккаунт только что создан».
 *
 * Ставит её вход, когда код из письма завершил регистрацию; снимает кабинет,
 * встретив нового читателя один раз. Между ними — полная загрузка страницы,
 * поэтому метка живёт в localStorage, а не в памяти.
 *
 * Хранилище бывает недоступно: приватное окно, запрет cookie, политика
 * браузера. Тогда метки просто нет — приветствие не главнее входа, и падать
 * из-за него нельзя.
 */
const KEY = "shakhbanov:welcome";

export function rememberWelcome(): void {
  try {
    window.localStorage.setItem(KEY, "1");
  } catch {
    // Хранилище закрыто: приветствия не будет, вход от этого не страдает.
  }
}

/** Возвращает метку и сразу снимает её: приветствие показывается один раз. */
export function takeWelcome(): boolean {
  try {
    if (window.localStorage.getItem(KEY) !== "1") return false;
    window.localStorage.removeItem(KEY);
    return true;
  } catch {
    return false;
  }
}

/**
 * Завершает вход: запоминает новичка и уводит по адресу возврата.
 *
 * Полной загрузкой, а не клиентским переходом. Окно входа живёт в отдельном
 * слоте макета и при клиентском переходе на страницу под ним осталось бы
 * открытым, а шапка показывала бы гостя до следующей загрузки: профиль
 * читателя запрашивается один раз на страницу.
 */
export function finishSignIn(next: string, registered: boolean): void {
  if (registered) rememberWelcome();
  hardNavigate(next);
}
