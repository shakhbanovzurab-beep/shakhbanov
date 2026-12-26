/** Выборка доски «квадраты против модулей»: другая дюжина студентов и суммы отклонений от прямой. */

import { at, type Line, type Point } from "../../../lib/metrics-regression";
import { stream } from "../../../lib/regression-random";
import { STUDENTS } from "./data";

/**
 * Другая выборка той же природы: те же часы, заново разыгранные баллы.
 *
 * Кнопка «другая выборка» была и в прежнем виджете, и она там же и нужна: без
 * неё легко решить, что 4.74 — это свойство подготовки к экзаменам, а не одной
 * случайной дюжины студентов. Баллы разыгрываются вокруг той же прямой с тем
 * же разбросом, так что меняется только выборка, а не закон.
 */
export function shuffled(seed: number): Point[] {
  if (seed === 0) return [...STUDENTS];
  const next = stream(seed);
  return STUDENTS.map((point) => {
    const u = Math.max(next(), 1e-12);
    const noise = Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * next());
    return { x: point.x, y: Math.round((47.9 + 4.74 * point.x + 4.9 * noise) * 100) / 100 };
  });
}

export function sumOfSquares(points: readonly Point[], line: Line): number {
  let total = 0;
  for (const point of points) total += (point.y - at(line, point.x)) ** 2;
  return total;
}

export function sumOfAbsolute(points: readonly Point[], line: Line): number {
  let total = 0;
  for (const point of points) total += Math.abs(point.y - at(line, point.x));
  return total;
}
