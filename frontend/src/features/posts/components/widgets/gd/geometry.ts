/**
 * Геометрия карты потерь: система координат и линии уровня.
 *
 * Лежит отдельно от разметки, потому что это не разметка. Поле рисуют три
 * доски, но пересчёт параметров в точки холста нужен и им самим — поставить
 * точку спуска, провести стрелку, положить след, — и держать его в файле с
 * компонентами значило бы, что половина файла к React отношения не имеет.
 */

import { type Curvature, loss, type Params, ring, type Sample } from "../../../lib/gd";

/** Логический холст квадратный: у осей разный смысл, но одинаковый запас по краям. */
export const VIEW = 480;
export const PAD = 38;
const INNER = VIEW - PAD * 2;

export type Window = {
  readonly minW: number;
  readonly maxW: number;
  readonly minB: number;
  readonly maxB: number;
};

/**
 * Проекция параметров в холст.
 *
 * Формула повторяет обратный пересчёт в `useDraggable` в точности: разойдись
 * они, и точка уезжала бы из-под курсора.
 */
export function px(w: number, win: Window): number {
  return PAD + ((w - win.minW) / (win.maxW - win.minW)) * INNER;
}

export function py(b: number, win: Window): number {
  return PAD + (1 - (b - win.minB) / (win.maxB - win.minB)) * INNER;
}

/** Координата с точностью до десятой: дальше её не видно, а путь кривой длинный. */
export function round(value: number): number {
  return Math.round(value * 10) / 10;
}

/** Сколько линий уровня рисовать. Больше — рябь, меньше — форма не читается. */
const RINGS = 8;
/** Во сколько раз самая внутренняя линия ниже самой внешней. */
const SPAN = 400;
/** Точек на эллипс: на вытянутой чаше меньшее число выдаёт себя изломами. */
const RING_POINTS = 96;

function path(points: readonly Params[], win: Window): string {
  let out = "";
  for (const point of points) {
    out += `${out === "" ? "M" : "L"}${round(px(point.w, win))} ${round(py(point.b, win))}`;
  }
  return out;
}

export type Contour = { readonly delta: number; readonly d: string };

/**
 * Линии уровня, разложенные по геометрической шкале.
 *
 * Равномерная шкала собрала бы их все у края окна: потери растут квадратично,
 * и половина окна по расстоянию — это четверть по высоте только у самого дна.
 */
export function contours(
  data: readonly Sample[],
  curve: Curvature,
  best: Params,
  win: Window,
): Contour[] {
  const floor = loss(data, best);
  let widest = 0;
  for (const corner of [
    { w: win.minW, b: win.minB },
    { w: win.minW, b: win.maxB },
    { w: win.maxW, b: win.minB },
    { w: win.maxW, b: win.maxB },
  ]) {
    widest = Math.max(widest, loss(data, corner) - floor);
  }
  if (widest <= 0) return [];

  const paths: Contour[] = [];
  for (let i = 0; i < RINGS; i += 1) {
    const delta = widest * SPAN ** (-i / (RINGS - 1));
    paths.push({ delta, d: path(ring(curve, best, delta, RING_POINTS), win) });
  }
  return paths;
}

/** Ломаная следа: пройденные положения параметров. */
export function trailPath(points: readonly Params[], win: Window): string {
  return path(points, win);
}
