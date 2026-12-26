/** Условия забега правил шага: данные, старт, окно карты, участники и запас точности. */

import { curvature, loss, optimum, type Params, type Sample } from "../../../lib/gd";
import { type Method } from "../../../lib/gd-steps";
import { type Window } from "./geometry";

/** Та же тройка точек, что и во всей статье: чаша вытянута в сорок шесть раз. */
export const DATA: readonly Sample[] = [
  { x: 1, y: 2 },
  { x: 2, y: 4 },
  { x: 3, y: 6 },
];

export const FROM: Params = { w: 0, b: 0 };

export const WIN: Window = { minW: -0.4, maxW: 3.2, minB: -1.4, maxB: 2.2 };

export const CURVE = curvature(DATA);

export const BEST = optimum(DATA);

export const FLOOR = loss(DATA, BEST);

export const RACE: readonly { readonly id: Method; readonly ru: string; readonly en: string }[] = [
  { id: "plain", ru: "обычный", en: "plain" },
  { id: "momentum", ru: "Momentum", en: "Momentum" },
  { id: "nesterov", ru: "Nesterov", en: "Nesterov" },
  { id: "adam", ru: "Adam", en: "Adam" },
];

/** Ниже этого потери не считаются: дальше у чисел двойной точности шум. */
export const DEPTH = 1e-16;

/** Сколько порядков показывать самое меньшее, чтобы шкала не схлопывалась. */
export const MIN_DECADES = 3;

/** Потери по шагам одного правила: берутся из следа, а не считаются заново. */
export function decay(trail: readonly Params[]): number[] {
  const values: number[] = [];
  for (const point of trail) {
    values.push(Math.max(loss(DATA, point) - FLOOR, DEPTH));
  }
  return values;
}
