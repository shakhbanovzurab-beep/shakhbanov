import type { Locale } from "@/shared/api/types";

/**
 * Память о том, что читатель уже видел приветствие Leo.
 *
 * Хранится в браузере: приветствие — вежливость при первом знакомстве, и
 * повторять его в каждом новом диалоге незачем. Сбрасывается только вместе с
 * данными сайта — при очистке истории или в приватном окне.
 */

/**
 * Версия в ключе: смысл значения может поменяться, старое читать нельзя.
 *
 * Язык в ключе: приветствие — реплика на языке страницы, и читатель,
 * увидевший русское, на английской версии сайта знакомится с Leo заново —
 * по-английски, а не молча.
 */
const greetingKey = (locale: Locale) => `shk-leo-greeted.v1.${locale}`;

export function hasSeenGreeting(locale: Locale): boolean {
  try {
    return localStorage.getItem(greetingKey(locale)) === "1";
  } catch {
    // Приватный режим: считаем, что читатель здесь впервые.
    return false;
  }
}

export function markGreetingSeen(locale: Locale): void {
  try {
    localStorage.setItem(greetingKey(locale), "1");
  } catch {
    // Записать нельзя — приветствие покажется и в следующий раз.
  }
}
