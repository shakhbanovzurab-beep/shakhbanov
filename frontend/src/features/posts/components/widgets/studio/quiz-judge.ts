import type { Item } from "../../../lib/studio-lesson-model";

/** Готов ли ответ к проверке: у множественного — выбрано хоть что-то, у
 *  числового — заполнены все поля. */
export function isReady(item: Item, chosen: readonly string[], typed: readonly string[]): boolean {
  if (item.kind === "multi") return chosen.length > 0;
  if (item.kind !== "number") return false;
  // Сначала длина: пока введено меньше полей, чем нужно, сравнивать нечего.
  if (typed.length < item.slots.length) return false;
  return item.slots.every((_, i) => (typed[i] ?? "").trim() !== "");
}

/**
 * Вердикт по кнопке «Ответить»: верно ли множественное или числовое задание.
 * У выбора и поиска вранья кнопки нет — они решаются щелчком, и здесь `null`.
 */
export function judge(item: Item, picked: ReadonlySet<string>, typed: readonly string[]): boolean | null {
  if (item.kind === "multi") {
    const right = item.options.flatMap((o) => (o.correct ? [o.id] : []));
    // Сначала размер, потом состав: при разной длине сравнивать нечего.
    return right.length === picked.size && right.every((id) => picked.has(id));
  }
  if (item.kind === "number") {
    // Читатель может ввести настоящий минус, дефис или пробелы — считается
    // ответ, а не способ его набрать.
    return item.slots.every((slot, i) => {
      const raw = (typed[i] ?? "").trim().replace(/−/g, "-").replace(/\s+/g, "");
      return raw !== "" && Number(raw) === slot.value;
    });
  }
  return null;
}
