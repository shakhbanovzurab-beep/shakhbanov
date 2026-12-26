/**
 * Лента меток: связь между временем в дорожке и предложением в тексте.
 *
 * Файл лежит рядом со звуком на CDN и содержит только начала кусков. Конца в
 * нём нет намеренно: конец куска — это начало следующего, и второе число
 * удвоило бы размер ради данных, которые уже есть. Побочный эффект важнее
 * экономии: подсветка не гаснет в паузе между фразами, потому что паузы как
 * отдельного промежутка не существует — она принадлежит своей фразе.
 *
 * Метки — это время дорожки, а не время на часах. Поэтому смена скорости
 * воспроизведения не может их сдвинуть: `currentTime` у элемента `audio`
 * измеряется в том же времени, что и они. Рассинхронизация появляется только
 * там, где положение считают своим таймером, — здесь такого таймера нет.
 */

/** Версия формата, которую понимает этот код. */
const SUPPORTED_VERSION = 1;

export type Cues = {
  readonly version: number;
  readonly duration_ms: number;
  /** Начало каждого предложения в миллисекундах, по порядку чтения. */
  readonly starts: readonly number[];
};

function isCues(value: unknown): value is Cues {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Partial<Cues>;
  return (
    candidate.version === SUPPORTED_VERSION &&
    typeof candidate.duration_ms === "number" &&
    Array.isArray(candidate.starts)
  );
}

/**
 * Скачивает ленту меток; null — её нет или она непонятного формата.
 *
 * Отказ здесь не отменяет прослушивания. Без меток проигрыватель остаётся
 * проигрывателем: звук идёт, перемотка работает, — пропадает только подсветка
 * и переход по щелчку. Это несравнимо лучше, чем не дать послушать статью
 * из-за недоступного вспомогательного файла.
 */
export async function fetchCues(url: string, signal?: AbortSignal): Promise<Cues | null> {
  try {
    const response = await fetch(url, { signal });
    if (!response.ok) return null;
    const payload: unknown = await response.json();
    return isCues(payload) ? payload : null;
  } catch {
    return null;
  }
}

/**
 * Номер предложения, звучащего в этот момент.
 *
 * Двоичный поиск, а не проход по списку: на длинном руководстве кусков за
 * полтысячи, а искать приходится в каждом кадре отрисовки. Разница между
 * девятью сравнениями и пятьюстами — это разница между незаметной работой и
 * просевшей частотой кадров на странице, по которой одновременно ещё и
 * прокручивают текст.
 */
export function segmentAt(cues: Cues, timeMs: number): number {
  const { starts } = cues;
  if (starts.length === 0 || timeMs < starts[0]) return 0;

  let low = 0;
  let high = starts.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if (starts[middle] <= timeMs) low = middle;
    else high = middle - 1;
  }
  return low;
}

/** Время начала предложения в секундах; для номера вне ленты — 0. */
export function timeOfSegment(cues: Cues, segment: number): number {
  const start = cues.starts[Math.max(0, Math.min(segment, cues.starts.length - 1))];
  return start === undefined ? 0 : start / 1000;
}
