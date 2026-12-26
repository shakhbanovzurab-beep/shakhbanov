/**
 * Где читатель остановился: в браузере и на сервере.
 *
 * Два хранилища не дублируют друг друга, а отвечают на разные вопросы.
 * Браузер помнит точную секунду — вплоть до середины фразы, — и помнит её для
 * гостя, у которого никакого сервера нет. Сервер помнит номер предложения, и
 * только он переносит место между телефоном и ноутбуком.
 *
 * Точность у них поэтому разная, и это не упущение. Номер предложения —
 * общая единица чтения и слушания: в секунды он переводится по ленте меток, в
 * место на странице — по пометке в разметке. Секунда же осмысленна только
 * внутри одной дорожки и при переходе к чтению не значит ничего.
 */

/** Версия ключа. Меняется вместе с формой значения: старое просто не читается. */
const KEY_PREFIX = "aud1:";
/** Дальше этого срока возвращаться некуда: материал давно дочитан или брошен. */
const MAX_AGE_MS = 1000 * 60 * 60 * 24 * 60;

export type SavedPosition = {
  /** Предложение, на котором остановились. */
  readonly segment: number;
  /** Точное место внутри дорожки, мс. */
  readonly ms: number;
  /** Когда сохранено — чтобы не предлагать вернуться в прошлогоднее. */
  readonly at: number;
};

function isPosition(value: unknown): value is SavedPosition {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Partial<SavedPosition>;
  return (
    typeof candidate.segment === "number" &&
    typeof candidate.ms === "number" &&
    typeof candidate.at === "number"
  );
}

/**
 * Читает сохранённое место.
 *
 * Обращение обёрнуто целиком: в приватном окне и при запрете сайту хранить
 * данные сам доступ к `localStorage` бросает исключение, а не возвращает
 * пусто. Проигрыватель от этого работать не перестаёт — он просто начинает
 * сначала.
 */
export function readPosition(postId: string): SavedPosition | null {
  try {
    const raw = window.localStorage.getItem(`${KEY_PREFIX}${postId}`);
    if (raw === null) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!isPosition(parsed) || Date.now() - parsed.at > MAX_AGE_MS) return null;
    return parsed;
  } catch {
    return null;
  }
}

/** Запоминает место в браузере. */
export function writePosition(postId: string, segment: number, ms: number): void {
  try {
    const payload: SavedPosition = { segment, ms: Math.round(ms), at: Date.now() };
    window.localStorage.setItem(`${KEY_PREFIX}${postId}`, JSON.stringify(payload));
  } catch {
    // Хранить негде — место не переживёт перезагрузку, и только.
  }
}

/** Забывает место: материал дослушан до конца. */
export function clearPosition(postId: string): void {
  try {
    window.localStorage.removeItem(`${KEY_PREFIX}${postId}`);
  } catch {
    // См. выше.
  }
}

/**
 * Сообщает серверу, до какого предложения дошёл слушатель.
 *
 * Тем же эндпоинтом, что и прогресс чтения, и это не экономия на ручках:
 * прогресс у материала один. Слушание — такое же продвижение по тексту, как
 * прокрутка, и раздельные счётчики означали бы, что «продолжить» показывает
 * то одно место, то другое в зависимости от того, как читатель провёл
 * прошлый вечер.
 *
 * Глубина прокрутки уходит нулевой намеренно: сервер берёт от неё максимум, и
 * ноль ничего не портит. Слушатель ничего не прокручивал, и записывать ему
 * прокрутку значило бы искажать статистику дочитываний.
 */
export function reportSegment(postId: string, segment: number, total: number): void {
  if (total <= 0) return;
  const percent = Math.max(0, Math.min(1, (segment + 1) / total));
  const payload = JSON.stringify({
    percent,
    scroll_depth: 0,
    seconds_spent: 0,
    segment,
  });
  try {
    navigator.sendBeacon?.(
      `/api/v1/posts/${postId}/progress`,
      new Blob([payload], { type: "application/json" }),
    );
  } catch {
    // Гость получит 401, сеть может лежать — ни то ни другое не касается
    // прослушивания.
  }
}
