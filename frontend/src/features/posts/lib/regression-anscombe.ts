/** Квартет Анскомба: четыре набора с одинаковыми сводками и разной формой. */

import type { Row } from "./regression";

/**
 * Четыре набора Фрэнсиса Анскомба, 1973 год.
 *
 * Числа приведены точно как в его статье. У всех четырёх совпадают средние,
 * дисперсии, корреляция, коэффициенты прямой и R² — а выглядят они совершенно
 * по-разному. Это и есть единственный по-настоящему убедительный довод за то,
 * чтобы смотреть на график, а не только на числа.
 */
export type Quartet = { readonly id: string; readonly points: readonly Row[] };

const XS = [10, 8, 13, 9, 11, 14, 6, 4, 12, 7, 5];

function pack(xs: readonly number[], ys: readonly number[]): Row[] {
  return xs.map((x, i) => ({ x: [x], y: ys[i] }));
}

export const ANSCOMBE: readonly Quartet[] = [
  {
    id: "i",
    points: pack(XS, [8.04, 6.95, 7.58, 8.81, 8.33, 9.96, 7.24, 4.26, 10.84, 4.82, 5.68]),
  },
  {
    id: "ii",
    points: pack(XS, [9.14, 8.14, 8.74, 8.77, 9.26, 8.1, 6.13, 3.1, 9.13, 7.26, 4.74]),
  },
  {
    id: "iii",
    points: pack(XS, [7.46, 6.77, 12.74, 7.11, 7.81, 8.84, 6.08, 5.39, 8.15, 6.42, 5.73]),
  },
  {
    id: "iv",
    points: pack(
      [8, 8, 8, 8, 8, 8, 8, 19, 8, 8, 8],
      [6.58, 5.76, 7.71, 8.84, 8.47, 7.04, 5.25, 12.5, 5.56, 7.91, 6.89],
    ),
  },
];

/** Коэффициент корреляции Пирсона между признаком и откликом. */
export function correlation(rows: readonly Row[]): number | null {
  const n = rows.length;
  if (n < 2) return null;
  let sx = 0;
  let sy = 0;
  for (const row of rows) {
    sx += row.x[0];
    sy += row.y;
  }
  const mx = sx / n;
  const my = sy / n;
  let cov = 0;
  let vx = 0;
  let vy = 0;
  for (const row of rows) {
    cov += (row.x[0] - mx) * (row.y - my);
    vx += (row.x[0] - mx) ** 2;
    vy += (row.y - my) ** 2;
  }
  return vx === 0 || vy === 0 ? null : cov / Math.sqrt(vx * vy);
}
