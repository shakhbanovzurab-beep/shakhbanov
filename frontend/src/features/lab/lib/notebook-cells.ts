/** Ячейки ноутбука как данные: тип, заготовка и операции над списком. */

import type { ExecutionResult, LabOutput } from "../types";

export type NotebookCell = {
  id: string;
  kind: "code" | "text";
  source: string;
  result: ExecutionResult | null;
  isRunning: boolean;
  /**
   * Вывод, пришедший потоком до конца счёта.
   *
   * Ради него ноутбук и читает поток: цикл с `tqdm` или с печатью на каждом
   * шаге показывает ход работы по мере счёта, а не выкладывает всё разом в
   * конце. Пустеет, когда приходит готовый результат.
   */
  live: LabOutput[];
};

/** Заготовка ячейки: то, чем ноутбук наполняют снаружи. */
export type CellSeed = { kind: NotebookCell["kind"]; source: string };

/** Общая пустая ссылка: новый литерал на каждую ячейку перерисовывал бы её. */
export const NOTHING: LabOutput[] = [];

/** Вставляет ячейку после названной, а без неё или при её отсутствии — в конец. */
export function inserted(current: NotebookCell[], cell: NotebookCell, after?: string): NotebookCell[] {
  if (after === undefined) return [...current, cell];
  const index = current.findIndex((item) => item.id === after);
  if (index < 0) return [...current, cell];
  return [...current.slice(0, index + 1), cell, ...current.slice(index + 1)];
}

/** Меняет вид ячейки; результат сбрасывается вместе с видом. */
export function withKind(current: NotebookCell[], id: string, kind: NotebookCell["kind"]): NotebookCell[] {
  return current.map((cell) =>
    cell.id === id ? { ...cell, kind, result: null, live: NOTHING } : cell,
  );
}

/** Убирает ячейку. */
export function without(current: NotebookCell[], id: string): NotebookCell[] {
  // Последнюю ячейку не удаляем: пустой ноутбук без единого поля ввода —
  // тупик, из которого читателю пришлось бы выбираться перезагрузкой.
  return current.length > 1 ? current.filter((cell) => cell.id !== id) : current;
}

/** Меняет ячейку местами с соседкой сверху или снизу. */
export function moved(current: NotebookCell[], id: string, direction: -1 | 1): NotebookCell[] {
  const index = current.findIndex((cell) => cell.id === id);
  const target = index + direction;
  if (index < 0 || target < 0 || target >= current.length) return current;
  const next = [...current];
  [next[index], next[target]] = [next[target], next[index]];
  return next;
}

/** Сбрасывает результаты всех ячеек: так выглядит ноутбук после перезапуска ядра. */
export function cleared(current: NotebookCell[]): NotebookCell[] {
  return current.map((cell) => ({ ...cell, result: null, isRunning: false, live: NOTHING }));
}
