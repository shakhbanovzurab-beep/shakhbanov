import { describe, expect, it } from "vitest";

import { boundary, classify, contrast, moments, type Sample, show, standardize } from "./knn";
import { DATA } from "./knn.samples";

describe("граница решения", () => {
  const bounds = { minX: -1, maxX: 7, minY: -1, maxY: 7 };

  it("рисует сетку заданного размера", () => {
    const grid = boundary(DATA, bounds, 3, "euclidean", "uniform", 8);
    expect(grid).toHaveLength(8);
    expect(grid[0]).toHaveLength(8);
  });

  it("относит углы к ближайшему облаку", () => {
    const grid = boundary(DATA, bounds, 3, "euclidean", "uniform", 8);
    // Первая строка — низ, левый нижний угол ближе к классу 0.
    expect(grid[0][0]).toBe(0);
    // Последняя строка — верх, правый верхний угол ближе к классу 1.
    expect(grid[7][7]).toBe(1);
  });

  it("усложняется при k = 1 и разглаживается при большом k", () => {
    const noisy: Sample[] = [...DATA, { x: 3, y: 3, label: 1 }, { x: 4, y: 2, label: 0 }];
    const count = (grid: number[][]) =>
      grid.flatMap((row, i) =>
        row.map((cell, j) =>
          (i > 0 && grid[i - 1][j] !== cell) || (j > 0 && row[j - 1] !== cell) ? 1 : 0,
        ),
      ).reduce((sum: number, value: number) => sum + value, 0);

    const sharp = count(boundary(noisy, bounds, 1, "euclidean", "uniform", 24));
    const smooth = count(boundary(noisy, bounds, 7, "euclidean", "uniform", 24));
    // Чем меньше соседей, тем более изрезана граница: это и есть переобучение.
    expect(sharp).toBeGreaterThan(smooth);
  });
});

describe("масштаб признаков", () => {
  it("считает среднее и разброс", () => {
    const { mean, deviation } = moments([2, 4, 4, 4, 5, 5, 7, 9]);
    expect(mean).toBeCloseTo(5, 10);
    expect(deviation).toBeCloseTo(2, 10);
  });

  it("не делит на ноль у постоянного признака", () => {
    expect(moments([3, 3, 3]).deviation).toBe(1);
    expect(moments([]).deviation).toBe(1);
  });

  it("приводит оба признака к нулю и единице", () => {
    const { data } = standardize(DATA);
    expect(moments(data.map((item) => item.x)).mean).toBeCloseTo(0, 10);
    expect(moments(data.map((item) => item.y)).deviation).toBeCloseTo(1, 10);
  });

  it("меняет ответ, когда один признак растянут по шкале", () => {
    // Зарплата в рублях и стаж в годах. Пока признаки в своих единицах,
    // расстояние целиком задаёт зарплата: сотня рублей перевешивает
    // девятнадцать лет стажа.
    const stretched: Sample[] = [
      { x: 50_000, y: 1, label: 0 },
      { x: 50_100, y: 20, label: 1 },
    ];
    const query = { x: 50_090, y: 1 };
    expect(classify(stretched, query, 1, "euclidean", "uniform")).toBe(1);

    const scaled = standardize(stretched);
    const scaledQuery = {
      x: (query.x - scaled.x.mean) / scaled.x.deviation,
      y: (query.y - scaled.y.mean) / scaled.y.deviation,
    };
    expect(classify(scaled.data, scaledQuery, 1, "euclidean", "uniform")).toBe(0);
  });
});

describe("проклятие размерности", () => {
  it("сближает ближнего и дальнего с ростом числа признаков", () => {
    const low = contrast(2, 400, 1).contrast;
    const mid = contrast(20, 400, 1).contrast;
    const high = contrast(200, 400, 1).contrast;
    expect(low).toBeGreaterThan(mid);
    expect(mid).toBeGreaterThan(high);
    // В двух измерениях дальний в разы дальше ближнего, в двухстах — уже нет.
    expect(low).toBeGreaterThan(3);
    expect(high).toBeLessThan(1);
  });

  it("повторяется при том же зерне", () => {
    expect(contrast(10, 100, 42)).toEqual(contrast(10, 100, 42));
  });
});

describe("оформление чисел", () => {
  it("рисует прочерк вместо неопределённого значения", () => {
    expect(show(null)).toBe("—");
    expect(show(Number.POSITIVE_INFINITY)).toBe("—");
    expect(show(1.239)).toBe("1.24");
  });
});
