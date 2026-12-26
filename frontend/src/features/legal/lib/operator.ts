/** Оператор, контакт, дата редакции и помощники сборки абзацев — общие для всех документов. */

export const OPERATOR = "Индивидуальный предприниматель Шахбанов Зураб Мухтарович";
export const OPERATOR_SHORT = "ИП Шахбанов З. М.";
export const CONTACT = "hello@shakhbanov.org";
export const SITE = "shakhbanov.org";
export const UPDATED = "2026-10-09";

/**
 * Регистрационные сведения оператора: по ним субъект и Роскомнадзор
 * опознают оператора. Номер в реестре операторов добавляется сюда, когда
 * Роскомнадзор внесёт уведомление (docs/legal/rkn-notification.md).
 *
 * Пустой элемент не выводится: придумать реквизит нельзя, и выдуманный ИНН
 * хуже отсутствующего.
 */
export const INN = "054203786124";
export const OGRNIP = "326050000099429";
const REQUISITES: readonly string[] = [`ИНН ${INN}`, `ОГРНИП ${OGRNIP}`];

/** Абзац с реквизитами; пустая строка означает «выводить нечего». */
export function requisitesLine(): string {
  return REQUISITES.length === 0 ? "" : `Регистрационные сведения: ${REQUISITES.join(", ")}.`;
}

/** Отбрасывает незаполненные абзацы, чтобы в документе не осталось дыр. */
export function paragraphs(...items: string[]): string[] {
  return items.filter((item) => item !== "");
}
