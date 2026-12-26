

/** Черновик вопроса: приписка фрагмента и высота поля. */

/**
 * Собирает вопрос с прикреплённым фрагментом.
 *
 * Фрагмент идёт первым и в кавычках: он же виден в реплике читателя, и тот
 * должен узнать, что именно ушло. Пустое поле означает вопрос по умолчанию —
 * тот самый «объясни этот фрагмент», который раньше отправлялся сам, минуя
 * читателя.
 */
export function withFragment(
  fragment: string,
  question: string,
  t: { leoFragmentLabel: string; leoFragmentAsk: string },
): string {
  return `${t.leoFragmentLabel}:\n«${fragment}»\n\n${question || t.leoFragmentAsk}`;
}

/**
 * Подгоняет высоту поля ввода под текст.
 *
 * Сначала height сбрасывается: иначе scrollHeight считался бы от уже
 * растянутого поля и оно не сжималось бы обратно. Верхнюю границу держит
 * max-height в классах, поэтому дальше поле прокручивается.
 */
export function resizeDraft(field: HTMLTextAreaElement): void {
  field.style.height = "auto";
  field.style.height = `${field.scrollHeight}px`;
}
