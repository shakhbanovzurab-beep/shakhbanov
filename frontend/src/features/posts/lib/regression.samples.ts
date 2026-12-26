import { expect } from "vitest";

import { type Row } from "./regression";

/** Три квартиры из разбора нормальных уравнений. Точки лежат на прямой ровно. */
export const FLATS: readonly Row[] = [
  { x: [50], y: 7 },
  { x: [60], y: 8 },
  { x: [80], y: 10 },
];

/** Двенадцать студентов: часы подготовки и балл. Данные с шумом. */
export const STUDENTS: readonly Row[] = [
  [7, 82.1], [4, 67.37], [8, 87.14], [5, 70.38], [7, 71.94], [10, 104.75],
  [3, 69.08], [7, 77.38], [8, 87.86], [5, 71.29], [4, 66.48], [8, 79.3],
].map(([x, y]) => ({ x: [x], y }));

export function near(value: number, expected: number, digits = 6): void {
  expect(value).toBeCloseTo(expected, digits);
}
