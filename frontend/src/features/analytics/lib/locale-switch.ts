/**
 * Смена языка как событие аналитики: отметка при клике, подтверждение по
 * прибытии.
 *
 * Переключатель — обычная ссылка с полной перезагрузкой (см. `LocaleToggle`),
 * поэтому в момент клика событие отправлять некуда и незачем: страница тут же
 * выгружается, и запрос оборвался бы, а клик ещё не значит, что переход
 * состоялся. Клик оставляет отметку в хранилище вкладки, а событие уходит со
 * страницы назначения — только если она отрисована на том языке, на который
 * переключались.
 *
 * Дублей нет по построению: отметка читается и стирается за один шаг, и
 * перезагрузка, «назад» или второй монтаж эффекта в строгом режиме находят
 * пустое место. Хранилище вкладки не делится с другими вкладками, а клики с
 * модификаторами (новая вкладка, окно) отметку не ставят вовсе.
 */

import type { Locale } from "@/shared/api/types";

const KEY = "shk-locale-switch";
/**
 * Сколько отметка ждёт прибытия. Полная загрузка страницы укладывается в
 * секунды; отметка старше — от перехода, который не состоялся, и ей нельзя
 * дать сработать на случайной следующей загрузке.
 */
const MAX_AGE_MS = 30_000;
const LOCALES: readonly Locale[] = ["ru", "en"];

export type LocaleSwitch = { from: Locale; to: Locale };

function isLocale(value: unknown): value is Locale {
  return LOCALES.includes(value as Locale);
}

/** Отметка перед переходом; ошибки хранилища гасятся — навигации они не мешают. */
export function rememberLocaleSwitch(from: Locale, to: Locale, now = Date.now()): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify({ from, to, at: now }));
  } catch {
    // Хранилище запрещено — событие просто не будет отправлено.
  }
}

/**
 * Забирает отметку и подтверждает переход: язык страницы совпал с целевым,
 * отметка свежая. Отметка стирается в любом случае — второй раз её не прочтёт
 * никто.
 */
export function takeLocaleSwitch(current: Locale, now = Date.now()): LocaleSwitch | null {
  let raw: string | null;
  try {
    raw = sessionStorage.getItem(KEY);
    if (raw === null) return null;
    sessionStorage.removeItem(KEY);
  } catch {
    return null;
  }
  try {
    const { from, to, at } = JSON.parse(raw) as { from?: unknown; to?: unknown; at?: unknown };
    if (!isLocale(from) || !isLocale(to) || from === to || to !== current) return null;
    if (typeof at !== "number" || now < at || now - at > MAX_AGE_MS) return null;
    return { from, to };
  } catch {
    return null;
  }
}

/** Клик, который откроет ссылку в этой же вкладке: левая кнопка без модификаторов. */
export function isSameTabClick(event: {
  button: number;
  metaKey: boolean;
  ctrlKey: boolean;
  shiftKey: boolean;
  altKey: boolean;
  defaultPrevented: boolean;
}): boolean {
  return (
    event.button === 0 &&
    !event.metaKey &&
    !event.ctrlKey &&
    !event.shiftKey &&
    !event.altKey &&
    !event.defaultPrevented
  );
}
