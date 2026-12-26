/**
 * Черновики кода в браузере.
 *
 * Читатель уходит со статьи и возвращается — набранный код должен остаться.
 * Пока нет учётной записи и синхронизации, это localStorage; когда появится
 * сервер прогресса, поменяется только реализация этих трёх функций.
 *
 * Ключ версионирован: формат черновика ещё будет меняться, а чужой старый
 * формат лучше молча пропустить, чем разбирать.
 */

const PREFIX = "lab.draft.v1.";

/** Больше этого в черновик не пишем: localStorage общий и не резиновый. */
const MAX_LENGTH = 20_000;

export function readDraft(exerciseId: string): string | null {
  try {
    const value = window.localStorage.getItem(PREFIX + exerciseId);
    return value === null || value === "" ? null : value;
  } catch {
    // Приватный режим и запрет хранилища — не повод ронять задание.
    return null;
  }
}

export function writeDraft(exerciseId: string, code: string): void {
  try {
    if (code.length > MAX_LENGTH) return;
    window.localStorage.setItem(PREFIX + exerciseId, code);
  } catch {
    // Переполненное хранилище тоже не должно мешать работе с кодом.
  }
}

export function clearDraft(exerciseId: string): void {
  try {
    window.localStorage.removeItem(PREFIX + exerciseId);
  } catch {
    // см. выше
  }
}
