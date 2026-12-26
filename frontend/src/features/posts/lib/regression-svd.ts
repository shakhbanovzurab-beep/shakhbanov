/** Сингулярное разложение матрицы плана с одним признаком и его пошаговая картинка. */

import type { Row } from "./regression";

/** Пара чисел: вектор в пространстве двух коэффициентов. */
export type Pair2 = readonly [number, number];

/**
 * Сингулярное разложение матрицы плана с одним признаком.
 *
 * Матрица тут `n × 2` — столбец единиц и столбец признака, — и разложение у
 * неё считается через собственные числа симметричной `XᵀX` два на два, для
 * которой есть замкнутая формула.
 *
 * Оговорка, без которой доска врала бы: так делать в настоящем счёте нельзя
 * ровно по той причине, о которой статья и говорит, — `XᵀX` возводит
 * обусловленность в квадрат. Здесь это допустимо, потому что доска рисует
 * картинку, а не считает ответ: коэффициенты на ней приходят из `fit`, где
 * стоит разложение Холецкого.
 */
export type Svd2 = {
  /** Сингулярные числа, от большего к меньшему: длины полуосей эллипса. */
  readonly s1: number;
  readonly s2: number;
  /** Правые сингулярные векторы — оси, вдоль которых идёт растяжение. */
  readonly v1: Pair2;
  readonly v2: Pair2;
  /** Отношение сингулярных чисел: во сколько раз эллипс вытянут. */
  readonly kappa: number;
};

export function svd2(rows: readonly Row[]): Svd2 {
  const n = rows.length;
  let sumX = 0;
  let sumXX = 0;
  for (const row of rows) {
    sumX += row.x[0];
    sumXX += row.x[0] * row.x[0];
  }
  // XᵀX = [[n, Σx], [Σx, Σx²]]
  const a = n;
  const c = sumX;
  const d = sumXX;

  const mid = (a + d) / 2;
  const gap = Math.hypot((a - d) / 2, c);
  const big = Math.max(mid + gap, 0);
  const small = Math.max(mid - gap, 0);

  const axis = (lambda: number): Pair2 => {
    if (c === 0) return lambda >= a ? [0, 1] : [1, 0];
    const length = Math.hypot(c, lambda - a);
    return [c / length, (lambda - a) / length];
  };

  const s1 = Math.sqrt(big);
  const s2 = Math.sqrt(small);
  return {
    s1,
    s2,
    v1: axis(big),
    v2: axis(small),
    kappa: s2 === 0 ? Number.POSITIVE_INFINITY : s1 / s2,
  };
}

/**
 * Единичная окружность, проведённая через три действия разложения.
 *
 * `stage` задаёт, сколько действий уже применено: 0 — сама окружность,
 * 1 — после поворота Vᵀ, 2 — после растяжения Σ, 3 — после поворота U.
 *
 * Последнее действие формы не меняет, и это и есть то, ради чего картинка
 * рисуется: искажает только Σ, а её вытянутость — это число обусловленности.
 */
export function circleStage(svd: Svd2, stage: number, count: number): Pair2[] {
  const points: Pair2[] = [];
  for (let i = 0; i <= count; i += 1) {
    const angle = (2 * Math.PI * i) / count;
    let x = Math.cos(angle);
    let y = Math.sin(angle);

    if (stage >= 1) {
      // Поворот Vᵀ: переходим в оси, вдоль которых идёт растяжение.
      const u = x * svd.v1[0] + y * svd.v1[1];
      const v = x * svd.v2[0] + y * svd.v2[1];
      x = u;
      y = v;
    }
    if (stage >= 2) {
      x *= svd.s1;
      y *= svd.s2;
    }
    if (stage >= 3) {
      // Поворот U. Для наглядности берём тот же угол, что и у Vᵀ, в обратную
      // сторону: у симметричной задачи повороты и правда взаимно обратны, а
      // главное здесь — что форма эллипса от этого действия не меняется.
      const u = x * svd.v1[0] - y * svd.v2[0];
      const v = x * svd.v1[1] - y * svd.v2[1];
      x = u;
      y = v;
    }
    points.push([x, y]);
  }
  return points;
}
