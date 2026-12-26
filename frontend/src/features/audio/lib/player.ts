/** Модель проигрывателя: шаги перемотки, скорости, состояние и действия панели, часы. */

/** Шаг перемотки назад и вперёд, секунды. Как у подкастов. */
export const REWIND_SECONDS = 10;
export const FORWARD_SECONDS = 30;
export const RATES = [0.75, 1, 1.25, 1.5, 1.75, 2] as const;
/** Ключ выбранной скорости: она принадлежит читателю, а не материалу. */
export const RATE_KEY = "aud1:rate";

/** Следующая скорость по кругу: кнопка перебирает их, а не открывает список. */
export function nextRate(rate: number): number {
  const at = RATES.indexOf(rate as (typeof RATES)[number]);
  return RATES[(at + 1) % RATES.length];
}

export type PlayerStatus = "idle" | "loading" | "playing" | "paused" | "ended" | "error";

export type AudioState = {
  readonly status: PlayerStatus;
  readonly rate: number;
  readonly volume: number;
  readonly muted: boolean;
  readonly follow: boolean;
  readonly durationSeconds: number;
};

export type AudioActions = {
  readonly toggle: () => void;
  readonly seekTo: (seconds: number) => void;
  readonly nudge: (seconds: number) => void;
  readonly stepSegment: (delta: number) => void;
  readonly setRate: (rate: number) => void;
  readonly cycleRate: () => void;
  readonly setVolume: (volume: number) => void;
  readonly toggleMuted: () => void;
  readonly setFollow: (follow: boolean) => void;
  readonly beginScrub: () => void;
  readonly endScrub: () => void;
};

/**
 * Ссылки на элементы, которыми движок управляет напрямую.
 *
 * Возвращаются по одной, а не связкой: связка — это объект, из которого при
 * отрисовке достают ссылку, и правило React о ссылках такое обращение
 * запрещает справедливо. Отдельные значения передаются в `ref=` как есть.
 */
export type AudioHandle = {
  readonly state: AudioState;
  readonly actions: AudioActions;
  /** Сам элемент `audio`. */
  readonly elementRef: React.RefObject<HTMLAudioElement | null>;
  /** Счётчик времени: текст меняется раз в секунду, мимо состояния React. */
  readonly clockRef: React.RefObject<HTMLSpanElement | null>;
  /**
   * Ползунок перемотки — он же полоса прогресса.
   *
   * Один элемент, а не ползунок поверх нарисованной полосы: `input` даёт
   * клавиатуру, роль и озвучивание значения бесплатно и правильно, а заливка
   * рисуется из его же свойства `--played`. Два элемента разъезжались бы на
   * кадр при каждой перемотке.
   */
  readonly scrubberRef: React.RefObject<HTMLInputElement | null>;
};

export function storedRate(): number {
  try {
    const raw = Number(window.localStorage.getItem(RATE_KEY));
    return RATES.includes(raw as (typeof RATES)[number]) ? raw : 1;
  } catch {
    return 1;
  }
}

/** Время в виде «12:34» — и «1:02:03» на материалах длиннее часа. */
export function clockText(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const minutes = Math.floor(total / 60) % 60;
  const hours = Math.floor(total / 3600);
  const pad = hours > 0 ? 2 : 1;
  const tail = `${String(minutes).padStart(pad, "0")}:${String(total % 60).padStart(2, "0")}`;
  return hours > 0 ? `${hours}:${tail}` : tail;
}

/** Что показывать на экране блокировки, пока звучит статья. */
export type NowPlaying = {
  readonly title: string;
  readonly author: string;
  readonly site: string;
  readonly cover: string;
};
