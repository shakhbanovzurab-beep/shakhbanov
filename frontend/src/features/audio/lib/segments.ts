/**
 * Предложения в разметке статьи: указатель, подсветка и место на экране.
 *
 * Номера проставлены бэкендом при публикации, здесь их только находят. Ни
 * одно из правил переноса предложения на клиенте не повторяется — и это
 * условие того, что подсветка стоит на произносимой фразе: вторая нарезка
 * текста разошлась бы с первой на первой же аббревиатуре.
 *
 * Одна фраза бывает помечена несколькими элементами: «Он писал <em>много</em>
 * и быстро.» — это три текстовых узла и три пометки с одним номером. Поэтому
 * указатель хранит список элементов на номер, а не один элемент.
 */

/** Корень текста статьи: в нём живут пометки предложений. */
export const ARTICLE_SELECTOR = ".art-body";

/** Класс подсвеченной фразы; описан в globals.css. */
const CURRENT_CLASS = "aud-now";

/**
 * Высота, на которой стоит «текущая» строка при взгляде на экран.
 *
 * Совпадает со `scroll-margin-top` заголовков: возврат по якорю ставит
 * заголовок ровно сюда, и точка, от которой начинается прослушивание,
 * совпадает с той, на которую смотрит читатель.
 */
const READING_LINE = 120;

export type SegmentIndex = {
  /** Элементы каждой фразы; у одной фразы их бывает несколько. */
  readonly byOrdinal: ReadonlyMap<number, readonly HTMLElement[]>;
  /** Номера фраз по порядку документа. */
  readonly ordered: readonly number[];
};

const EMPTY: SegmentIndex = { byOrdinal: new Map(), ordered: [] };

/**
 * Собирает указатель одним проходом по разметке.
 *
 * Один раз при запуске, а не при каждом обращении: `querySelectorAll` по
 * атрибуту обходит поддерево целиком, и вызывать его в кадре отрисовки —
 * значит обходить статью шестьдесят раз в секунду.
 */
export function indexSegments(root: ParentNode | null): SegmentIndex {
  if (root === null) return EMPTY;
  const byOrdinal = new Map<number, HTMLElement[]>();
  const ordered: number[] = [];

  for (const element of root.querySelectorAll<HTMLElement>("[data-s]")) {
    const ordinal = Number(element.dataset.s);
    if (!Number.isInteger(ordinal)) continue;
    const known = byOrdinal.get(ordinal);
    if (known) {
      known.push(element);
      continue;
    }
    byOrdinal.set(ordinal, [element]);
    ordered.push(ordinal);
  }
  return { byOrdinal, ordered };
}

/**
 * Переносит подсветку с одной фразы на другую.
 *
 * Напрямую в DOM, мимо состояния React. Фраза сменяется каждые несколько
 * секунд, но проверка «не сменилась ли» идёт в каждом кадре, и состояние
 * означало бы перерисовку дерева статьи на каждой точке. Дерево это большое —
 * в длинном руководстве полтысячи абзацев, — а меняются в нём два класса.
 */
export function moveHighlight(index: SegmentIndex, from: number | null, to: number | null): void {
  if (from !== null) {
    for (const element of index.byOrdinal.get(from) ?? []) element.classList.remove(CURRENT_CLASS);
  }
  if (to !== null) {
    for (const element of index.byOrdinal.get(to) ?? []) element.classList.add(CURRENT_CLASS);
  }
}

/** Первый элемент фразы — тот, к которому прокручивают и от которого меряют. */
function anchorOf(index: SegmentIndex, ordinal: number): HTMLElement | null {
  return index.byOrdinal.get(ordinal)?.[0] ?? null;
}

/**
 * Фраза, на которую читатель сейчас смотрит.
 *
 * Двоичный поиск по документу, а не проход по всем пометкам: в обычном
 * однополосном тексте элементы идут сверху вниз, и верх каждого следующего не
 * выше предыдущего. Полтысячи обращений к `getBoundingClientRect` подряд —
 * это принудительный пересчёт вёрстки на глазах у читателя; десять обращений
 * не заметны.
 */
export function segmentInView(index: SegmentIndex): number {
  const { ordered } = index;
  if (ordered.length === 0) return 0;

  let low = 0;
  let high = ordered.length - 1;
  let found = ordered[0];
  while (low <= high) {
    const middle = (low + high) >> 1;
    const element = anchorOf(index, ordered[middle]);
    if (element === null) break;
    if (element.getBoundingClientRect().top <= READING_LINE) {
      found = ordered[middle];
      low = middle + 1;
    } else {
      high = middle - 1;
    }
  }
  return found;
}

/** Видна ли фраза на экране целиком — тогда прокручивать к ней незачем. */
export function isSegmentVisible(index: SegmentIndex, ordinal: number): boolean {
  const element = anchorOf(index, ordinal);
  if (element === null) return false;
  const box = element.getBoundingClientRect();
  return box.top >= READING_LINE && box.bottom <= window.innerHeight - READING_LINE / 2;
}

/**
 * Прокручивает текст к фразе.
 *
 * Плавность отключается там, где читатель попросил об этом системной
 * настройкой: движущийся сам по себе текст — частая причина укачивания, а
 * здесь он движется без действия читателя каждые несколько секунд.
 */
export function scrollToSegment(index: SegmentIndex, ordinal: number): void {
  const element = anchorOf(index, ordinal);
  if (element === null) return;
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  element.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "center" });
}

/** Номер фразы, в которую попал щелчок; null — щёлкнули мимо текста. */
export function segmentOfEvent(target: EventTarget | null): number | null {
  if (!(target instanceof Element)) return null;
  // Ссылки, кнопки и поля внутри статьи остаются собой: щелчок по сноске
  // обязан вести по сноске, а не перематывать озвучку.
  if (target.closest("a, button, input, textarea, select, [role='button']")) return null;
  const marked = target.closest<HTMLElement>("[data-s]");
  if (marked === null) return null;
  const ordinal = Number(marked.dataset.s);
  return Number.isInteger(ordinal) ? ordinal : null;
}
