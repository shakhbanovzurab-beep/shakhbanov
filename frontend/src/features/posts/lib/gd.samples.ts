import { expect } from "vitest";

import { type Params, type Sample } from "./gd";

/** Три точки, лежащие точно на `y = 2x`: пример из статьи. */
export const LINE: readonly Sample[] = [
  { x: 1, y: 2 },
  { x: 2, y: 4 },
  { x: 3, y: 6 },
];

export const ZERO: Params = { w: 0, b: 0 };

export function near(value: number, expected: number, digits = 6): void {
  expect(value).toBeCloseTo(expected, digits);
}
