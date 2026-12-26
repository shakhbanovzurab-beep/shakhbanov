/** Выборки доски «ландшафт потерь»: признак как есть и центрированный, у каждой своё окно карты и своя скорость обучения. */

import { type Params, type Sample } from "../../../lib/gd";
import { type Window } from "./geometry";

/** Три точки на прямой `y = 2x` — тот же пример, что разобран в статье по шагам. */
export const RAW: readonly Sample[] = [
  { x: 1, y: 2 },
  { x: 2, y: 4 },
  { x: 3, y: 6 },
];

/** Та же выборка с вычтенным средним по признаку: сумма x обращается в ноль. */
export const CENTRED: readonly Sample[] = RAW.map((point) => ({ x: point.x - 2, y: point.y }));

export type Which = "raw" | "centred";

export type Setup = {
  readonly data: readonly Sample[];
  readonly win: Window;
  readonly from: Params;
  readonly rateMax: number;
  readonly rateStep: number;
  readonly rate: number;
};

export const SETUPS: Record<Which, Setup> = {
  raw: {
    data: RAW,
    win: { minW: -1, maxW: 5, minB: -3, maxB: 3 },
    from: { w: 0, b: 0 },
    rateMax: 0.24,
    rateStep: 0.002,
    rate: 0.1,
  },
  centred: {
    data: CENTRED,
    win: { minW: -1, maxW: 5, minB: 1, maxB: 7 },
    from: { w: 0, b: 1.6 },
    rateMax: 1.3,
    rateStep: 0.01,
    rate: 0.4,
  },
};

/** Сколько шагов держим, прежде чем признать, что спуск не дошёл. */
export const CAP = 4000;
