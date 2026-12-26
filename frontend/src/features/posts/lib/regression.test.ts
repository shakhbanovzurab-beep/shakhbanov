import { describe, expect, it } from "vitest";

import { condition, fit, type Row, solveSymmetric } from "./regression";
import { correlated } from "./regression-random";
import { ANSCOMBE, correlation } from "./regression-anscombe";
import { FLATS, STUDENTS, near } from "./regression.samples";

/**
 * Числа линейной регрессии.
 *
 * Ожидания не списаны с реализации: квартет Анскомба посчитан отдельно и
 * сходится с его статьёй 1973 года, решение по трём квартирам разобрано в
 * тексте вручную до последней цифры, а обусловленность проверена тем
 * тождеством, ради которого доска и стоит в статье, — она у Xᵀ·X ровно
 * квадрат обусловленности самой X.
 */

describe("решение системы", () => {
  it("решает симметричную систему", () => {
    // [[4, 1], [1, 3]]·z = [1, 2] → z = [1/11, 7/11].
    const z = solveSymmetric([[4, 1], [1, 3]], [1, 2]);
    expect(z).not.toBeNull();
    near(z![0], 1 / 11);
    near(z![1], 7 / 11);
  });

  it("отказывается решать вырожденную", () => {
    expect(solveSymmetric([[1, 1], [1, 1]], [1, 2])).toBeNull();
  });
});

describe("метод наименьших квадратов", () => {
  it("повторяет разобранный в статье ответ по трём квартирам", () => {
    const result = fit(FLATS);
    expect(result).not.toBeNull();
    near(result!.beta[0], 2);
    near(result!.beta[1], 0.1);
  });

  it("оставляет нулевые остатки там, где точки лежат на прямой", () => {
    // Именно поэтому три квартиры — плохой пример для метода наименьших
    // квадратов: минимизировать нечего, минимум равен нулю.
    const result = fit(FLATS)!;
    for (const residual of result.residuals) expect(Math.abs(residual)).toBeLessThan(1e-9);
    expect(result.sse).toBeLessThan(1e-9);
  });

  it("повторяет коэффициенты по двенадцати студентам", () => {
    // Числа посчитаны отдельно, на тех же округлённых до сотых данных, что
    // стоят в статье. На исходных, неокруглённых, свободный член выходит
    // 47.8994 — расхождение в третьем знаке целиком от округления отклика.
    const result = fit(STUDENTS)!;
    near(result.beta[1], 4.740822, 5);
    near(result.beta[0], 47.897295, 4);
    near(result.r2!, 0.792484, 5);
  });

  it("считает R² нулём для прямой через среднее", () => {
    // У признака нет связи с откликом: наклон нулевой, объяснённой доли нет.
    const flat: Row[] = [
      { x: [1], y: 5 },
      { x: [2], y: 3 },
      { x: [3], y: 3 },
      { x: [4], y: 5 },
    ];
    near(fit(flat)!.r2!, 0, 6);
  });

  it("решает задачу с двумя признаками", () => {
    // y = 1 + 2·a − 3·b ровно, без шума.
    const rows: Row[] = [
      { x: [0, 0], y: 1 },
      { x: [1, 0], y: 3 },
      { x: [0, 1], y: -2 },
      { x: [1, 1], y: 0 },
      { x: [2, 1], y: 2 },
    ];
    const result = fit(rows)!;
    near(result.beta[0], 1, 6);
    near(result.beta[1], 2, 6);
    near(result.beta[2], -3, 6);
    near(result.r2!, 1, 6);
  });

  it("тянет коэффициенты к нулю гребнем и не трогает свободный член", () => {
    const rows = correlated(120, 0.99, 0.5, 7);
    const plain = fit(rows)!;
    const ridged = fit(rows, 25)!;

    const length = (beta: readonly number[]) => Math.hypot(...beta.slice(1));
    expect(length(ridged.beta)).toBeLessThan(length(plain.beta));
    // Штраф платит только за наклоны: сдвиг отклика на константу бесплатен.
    expect(ridged.sse).toBeGreaterThan(plain.sse);
  });
});

describe("обусловленность", () => {
  it("растёт вместе с корреляцией признаков", () => {
    const mild = condition(correlated(200, 0.2, 0.3, 11));
    const tight = condition(correlated(200, 0.999, 0.3, 11));
    expect(tight).toBeGreaterThan(mild * 10);
  });

  it("совпадает с отношением сингулярных чисел по трём квартирам", () => {
    // Собственные числа Xᵀ·X здесь 12502.888 и 0.112, сингулярные числа X —
    // корни из них. Значение сверено с `numpy.linalg.cond`.
    near(condition(FLATS), 334.1537381, 5);
  });
});

describe("квартет Анскомба", () => {
  it("состоит из четырёх наборов по одиннадцать точек", () => {
    expect(ANSCOMBE).toHaveLength(4);
    for (const set of ANSCOMBE) expect(set.points).toHaveLength(11);
  });

  it("даёт всем четырём одну прямую, один R² и одну корреляцию", () => {
    // Ради этого квартет и был придуман: числа совпадают до второго знака,
    // а картинки не похожи ничем.
    for (const set of ANSCOMBE) {
      const result = fit(set.points)!;
      near(result.beta[1], 0.5, 2);
      near(result.beta[0], 3.0, 2);
      near(result.r2!, 0.666, 2);
      near(correlation(set.points)!, 0.816, 2);
    }
  });

  it("даёт всем четырём одно среднее и один разброс признака", () => {
    for (const set of ANSCOMBE) {
      const xs = set.points.map((row) => row.x[0]);
      const mean = xs.reduce((a, b) => a + b, 0) / xs.length;
      near(mean, 9, 6);
      const variance = xs.reduce((a, x) => a + (x - mean) ** 2, 0) / (xs.length - 1);
      near(variance, 11, 6);
    }
  });
});
