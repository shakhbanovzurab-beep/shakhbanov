/** Спуск на задаче студентов: лучшая прямая, средний квадрат ошибки, его градиент и скорость обучения. */

import { at, fitLeastSquares, type Line } from "../../../lib/metrics-regression";
import { STUDENTS } from "./data";

export const BEST = fitLeastSquares(STUDENTS) as Line;

export function mse(line: Line): number {
  let total = 0;
  for (const point of STUDENTS) total += (point.y - at(line, point.x)) ** 2;
  return total / STUDENTS.length;
}

/** Градиент среднего квадрата ошибки по свободному члену и наклону. */
export function gradient(line: Line): { b0: number; b1: number } {
  let byB0 = 0;
  let byB1 = 0;
  for (const point of STUDENTS) {
    const error = at(line, point.x) - point.y;
    byB0 += error;
    byB1 += error * point.x;
  }
  const scale = 2 / STUDENTS.length;
  return { b0: byB0 * scale, b1: byB1 * scale };
}

/**
 * Скорость обучения.
 *
 * Число снято с замера, а не выбрано: у этой задачи собственные числа матрицы
 * вторых производных равны 90.15 и 0.18, то есть вытянутость чаши — 501, а
 * порог устойчивости шага — 0.0222. Здесь взято 0.02, девять десятых от
 * порога; при 0.024 спуск разваливается, и это можно проверить, поправив
 * одну строку.
 *
 * Вытянутость такая потому, что признак не приведён к общему масштабу: часы
 * идут от трёх до десяти, а столбец единиц — это единицы. Ровно этот эффект и
 * чинит центрирование, о котором говорит соседний раздел статьи.
 */
export const RATE = 0.02;

export const BEST_MSE = mse(BEST);
