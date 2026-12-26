/** Разбиение баллов доски «порог, ROC и PR» на корзины гистограммы. */

import { type Scored } from "../../../lib/metrics";

export const BINS = 40;

/** Гистограмма баллов по классам: сколько объектов попало в каждую корзину. */
export function histogram(data: readonly Scored[]): { positive: number[]; negative: number[]; peak: number } {
  const positive = new Array<number>(BINS).fill(0);
  const negative = new Array<number>(BINS).fill(0);
  for (const { score, label } of data) {
    const bin = Math.min(BINS - 1, Math.floor(score * BINS));
    if (label === 1) positive[bin] += 1;
    else negative[bin] += 1;
  }
  const peak = Math.max(1, ...positive, ...negative);
  return { positive, negative, peak };
}
