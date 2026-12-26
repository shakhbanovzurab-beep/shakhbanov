/**
 * Постоянный идентификатор браузера.
 *
 * Нужен ровно для одного: чтобы подсказки под полем ввода различались у
 * разных читателей и не прыгали у одного и того же в течение дня. Это
 * случайное число в localStorage — оно никуда не отправляется, ни с чем не
 * связывается и живёт до очистки данных сайта.
 */

/** Версия в ключе: смысл значения может поменяться, старое читать нельзя. */
const VISITOR_KEY = "shk-visitor.v1";

/** Запасной идентификатор на случай, когда хранилище недоступно. */
let ephemeral: string | null = null;

export function getVisitorId(): string {
  try {
    const stored = localStorage.getItem(VISITOR_KEY);
    if (stored) return stored;

    const issued = createId();
    localStorage.setItem(VISITOR_KEY, issued);
    return issued;
  } catch {
    // Приватное окно: идентификатор живёт до перезагрузки страницы.
    ephemeral ??= createId();
    return ephemeral;
  }
}

/** randomUUID нет на http без TLS — там достаточно и обычного случайного числа. */
function createId(): string {
  return typeof crypto.randomUUID === "function"
    ? crypto.randomUUID()
    : Math.random().toString(36).slice(2);
}
