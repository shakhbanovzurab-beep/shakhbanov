import { describe, expect, it } from "vitest";

import { classify, distance, neighbours, regress, type Sample, vote, weightOf } from "./knn";
import { DATA } from "./knn.samples";

describe("расстояния", () => {
  const a = { x: 0, y: 0 };
  const b = { x: 3, y: 4 };

  it("считает три метрики на египетском треугольнике", () => {
    expect(distance(a, b, "euclidean")).toBe(5);
    expect(distance(a, b, "manhattan")).toBe(7);
    expect(distance(a, b, "chebyshev")).toBe(4);
  });

  it("симметрично и равно нулю до самой себя", () => {
    expect(distance(a, b, "euclidean")).toBe(distance(b, a, "euclidean"));
    expect(distance(a, a, "manhattan")).toBe(0);
  });

  it("расходится по метрикам там, где разница по одной оси велика", () => {
    // Манхэттен складывает, Чебышёв берёт максимум: на «почти совпавших,
    // кроме одного признака» объектах они говорят разное.
    const far = { x: 10, y: 0.1 };
    expect(distance(a, far, "manhattan")).toBeCloseTo(10.1, 10);
    expect(distance(a, far, "chebyshev")).toBe(10);
  });
});

describe("поиск соседей", () => {
  it("возвращает k ближайших по возрастанию расстояния", () => {
    const found = neighbours(DATA, { x: 0.2, y: 0.2 }, 3, "euclidean");
    expect(found).toHaveLength(3);
    expect(found.map((item) => item.sample.label)).toEqual([0, 0, 0]);
    expect(found[0].distance).toBeLessThanOrEqual(found[1].distance);
    expect(found[1].distance).toBeLessThanOrEqual(found[2].distance);
  });

  it("не отдаёт больше объектов, чем есть в выборке", () => {
    expect(neighbours(DATA, { x: 0, y: 0 }, 99, "euclidean")).toHaveLength(DATA.length);
    expect(neighbours(DATA, { x: 0, y: 0 }, 0, "euclidean")).toHaveLength(0);
  });

  it("разрешает совпавшие расстояния по номеру, а не как придётся", () => {
    // Четыре точки на равном расстоянии от начала координат.
    const ring: Sample[] = [
      { x: 1, y: 0, label: 0 },
      { x: -1, y: 0, label: 1 },
      { x: 0, y: 1, label: 2 },
      { x: 0, y: -1, label: 3 },
    ];
    const first = neighbours(ring, { x: 0, y: 0 }, 2, "euclidean");
    const second = neighbours(ring, { x: 0, y: 0 }, 2, "euclidean");
    expect(first.map((item) => item.index)).toEqual([0, 1]);
    expect(second.map((item) => item.index)).toEqual(first.map((item) => item.index));
  });

  it("меняет состав соседей вместе с метрикой", () => {
    const data: Sample[] = [
      { x: 3, y: 3, label: 0 },
      { x: 5, y: 0, label: 1 },
    ];
    // Евклид: √18 ≈ 4.24 против 5 — ближе первая.
    expect(neighbours(data, { x: 0, y: 0 }, 1, "euclidean")[0].sample.label).toBe(0);
    // Манхэттен: 6 против 5 — ближе вторая.
    expect(neighbours(data, { x: 0, y: 0 }, 1, "manhattan")[0].sample.label).toBe(1);
  });
});

describe("голосование", () => {
  it("выбирает класс большинства соседей", () => {
    const list = neighbours(DATA, { x: 0.5, y: 0.5 }, 3, "euclidean");
    expect(vote(list, "uniform").winner).toBe(0);
  });

  it("сообщает о ничьей, а не скрывает её", () => {
    // Запрос ровно посередине между двумя объектами разных классов.
    const pair: Sample[] = [
      { x: 0, y: 0, label: 0 },
      { x: 2, y: 0, label: 1 },
    ];
    const result = vote(neighbours(pair, { x: 1, y: 0 }, 2, "euclidean"), "uniform");
    expect(result.tied).toEqual([0, 1]);
    // Победитель выбран по меньшей метке — детерминированно, но произвольно.
    expect(result.winner).toBe(0);
  });

  it("разводит ничью весом по расстоянию", () => {
    const data: Sample[] = [
      { x: 1, y: 0, label: 0 },
      { x: 4, y: 0, label: 1 },
    ];
    expect(vote(neighbours(data, { x: 0, y: 0 }, 2, "euclidean"), "uniform").tied).toHaveLength(2);
    const weighted = vote(neighbours(data, { x: 0, y: 0 }, 2, "euclidean"), "distance");
    expect(weighted.tied).toEqual([0]);
    expect(weighted.scores.get(0)).toBeCloseTo(1, 10);
    expect(weighted.scores.get(1)).toBeCloseTo(0.25, 10);
  });

  it("отдаёт совпавшему объекту бесконечный вес", () => {
    const exact = neighbours(DATA, { x: 0, y: 0 }, 1, "euclidean")[0];
    expect(weightOf(exact, "distance")).toBe(Number.POSITIVE_INFINITY);
    expect(weightOf(exact, "uniform")).toBe(1);
  });

  it("ничего не решает на пустом списке", () => {
    expect(vote([], "uniform").winner).toBeNull();
    expect(classify([], { x: 0, y: 0 }, 3, "euclidean", "uniform")).toBeNull();
  });
});

describe("регрессия", () => {
  const points: Sample[] = [
    { x: 0, y: 0, label: 10 },
    { x: 2, y: 0, label: 20 },
    { x: 4, y: 0, label: 30 },
  ];

  it("берёт простое среднее меток соседей", () => {
    expect(regress(points, { x: 1, y: 0 }, 2, "euclidean", "uniform")).toBeCloseTo(15, 10);
  });

  it("сдвигает ответ к ближнему соседу при весе по расстоянию", () => {
    // Расстояния 0.5 и 1.5: веса 2 и 2/3, ответ ближе к 10, чем 15.
    const value = regress(points, { x: 0.5, y: 0 }, 2, "euclidean", "distance") ?? 0;
    expect(value).toBeGreaterThan(10);
    expect(value).toBeLessThan(15);
    expect(value).toBeCloseTo((2 * 10 + (2 / 3) * 20) / (2 + 2 / 3), 10);
  });

  it("возвращает метку объекта, если запрос с ним совпал", () => {
    expect(regress(points, { x: 2, y: 0 }, 3, "euclidean", "distance")).toBe(20);
  });

  it("не считает ничего на пустой выборке", () => {
    expect(regress([], { x: 0, y: 0 }, 3, "euclidean", "uniform")).toBeNull();
  });
});
