/** Геометрия графиков доски «порог, ROC и PR»: размеры полотен и перевод долей в координаты. */

import { type CurvePoint } from "../../../lib/metrics";

export const PLOT_W = 520;

export const PLOT_H = 190;

export const AXIS_W = 240;

export const PAD = 30;

export const INNER = AXIS_W - PAD - 12;

/** Координата на квадратном графике: доля от 0 до 1 по горизонтали. */
export function px(value: number): number {
  return PAD + value * INNER;
}

/** То же по вертикали: ноль внизу. */
export function py(value: number): number {
  return PAD + (1 - value) * INNER;
}

/** Ломаная по точкам кривой. Координаты округляются: доля пикселя не видна. */
export function path(points: readonly CurvePoint[]): string {
  return points
    .map((point, index) => `${index === 0 ? "M" : "L"}${px(point.x).toFixed(1)} ${py(point.y).toFixed(1)}`)
    .join(" ");
}
