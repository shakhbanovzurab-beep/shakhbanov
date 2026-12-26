import { describe, expect, it } from "vitest";

import { condition } from "./regression";
import { correlated, normal, resample, stream } from "./regression-random";
import { circleStage, svd2 } from "./regression-svd";
import { FLATS, STUDENTS, near } from "./regression.samples";

describe("воспроизводимая случайность", () => {
  it("повторяется на том же зерне и меняется на другом", () => {
    expect(correlated(20, 0.5, 1, 3)).toEqual(correlated(20, 0.5, 1, 3));
    expect(correlated(20, 0.5, 1, 3)).not.toEqual(correlated(20, 0.5, 1, 4));
  });

  it("задаёт корреляцию числом, а не на глаз", () => {
    for (const target of [0, 0.5, 0.9, 0.99]) {
      const rows = correlated(4000, target, 0.1, 5);
      const a = rows.map((row) => row.x[0]);
      const b = rows.map((row) => row.x[1]);
      const mean = (v: number[]) => v.reduce((s, x) => s + x, 0) / v.length;
      const ma = mean(a);
      const mb = mean(b);
      let cov = 0;
      let va = 0;
      let vb = 0;
      for (let i = 0; i < rows.length; i += 1) {
        cov += (a[i] - ma) * (b[i] - mb);
        va += (a[i] - ma) ** 2;
        vb += (b[i] - mb) ** 2;
      }
      expect(Math.abs(cov / Math.sqrt(va * vb) - target)).toBeLessThan(0.05);
    }
  });

  it("даёт нормальный шум с единичным разбросом", () => {
    const next = stream(9);
    let sum = 0;
    let square = 0;
    const size = 20_000;
    for (let i = 0; i < size; i += 1) {
      const value = normal(next);
      sum += value;
      square += value * value;
    }
    expect(Math.abs(sum / size)).toBeLessThan(0.05);
    expect(Math.abs(square / size - 1)).toBeLessThan(0.05);
  });

  it("берёт выборку с возвращением того же размера", () => {
    const rows = correlated(50, 0.5, 1, 2);
    const again = resample(rows, 13);
    expect(again).toHaveLength(50);
    // Выборка с возвращением почти наверняка повторяет хотя бы одно
    // наблюдение: на полусотне вероятность обратного исчезающе мала.
    expect(new Set(again.map((row) => row.y)).size).toBeLessThan(50);
  });
});

describe("сингулярное разложение", () => {
  it("совпадает с numpy по трём квартирам", () => {
    // Эталон снят `numpy.linalg.svd`: 111.816314 и 0.334625.
    const svd = svd2(FLATS);
    near(svd.s1, 111.816314, 5);
    near(svd.s2, 0.334625, 5);
    near(svd.kappa, 334.153738, 4);
  });

  it("совпадает с numpy по двенадцати студентам", () => {
    const svd = svd2(STUDENTS);
    near(svd.s1, 23.257695, 5);
    near(svd.s2, 1.039058, 5);
    near(svd.kappa, 22.383444, 5);
  });

  it("даёт ортогональные единичные оси", () => {
    const svd = svd2(STUDENTS);
    near(Math.hypot(...svd.v1), 1, 9);
    near(Math.hypot(...svd.v2), 1, 9);
    near(svd.v1[0] * svd.v2[0] + svd.v1[1] * svd.v2[1], 0, 9);
  });

  it("сходится с обусловленностью, посчитанной отдельно", () => {
    for (const rows of [FLATS, STUDENTS]) {
      near(svd2(rows).kappa, condition(rows), 4);
    }
  });
});

describe("окружность под разложением", () => {
  const svd = svd2(STUDENTS);

  it("оставляет окружность единичной до всех действий", () => {
    for (const [x, y] of circleStage(svd, 0, 24)) near(Math.hypot(x, y), 1, 9);
  });

  it("не меняет длин при повороте Vᵀ", () => {
    // Поворот — это то действие, которое ничего не искажает. Проверять это
    // стоит именно так: после него все точки по-прежнему на единичном круге.
    for (const [x, y] of circleStage(svd, 1, 24)) near(Math.hypot(x, y), 1, 9);
  });

  it("растягивает окружность в эллипс с полуосями из сингулярных чисел", () => {
    let longest = 0;
    let shortest = Number.POSITIVE_INFINITY;
    for (const [x, y] of circleStage(svd, 2, 20_000)) {
      const length = Math.hypot(x, y);
      if (length > longest) longest = length;
      if (length < shortest) shortest = length;
    }
    // Точек нарочно двадцать тысяч. На двухстах сорока короткая полуось
    // промахивается на три процента, и не из-за реализации: у эллипса с
    // вытянутостью в двадцать два раза радиус у короткой оси меняется резко,
    // и равномерный шаг по углу в её вершину не попадает.
    near(longest, svd.s1, 3);
    near(shortest, svd.s2, 3);
  });

  it("не меняет формы поворотом U", () => {
    // Вся вытянутость приходит от Σ; U только поворачивает. Поэтому длины
    // полуосей после четвёртого действия те же, что после третьего.
    const before = circleStage(svd, 2, 240).map(([x, y]) => Math.hypot(x, y));
    const after = circleStage(svd, 3, 240).map(([x, y]) => Math.hypot(x, y));
    near(Math.max(...after), Math.max(...before), 6);
    near(Math.min(...after), Math.min(...before), 6);
  });
});
