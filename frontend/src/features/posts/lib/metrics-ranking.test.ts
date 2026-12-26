import { describe, expect, it } from "vitest";

import { percent, show } from "./metrics";
import { dcg, rank } from "./metrics-ranking";

describe("метрики ранжирования", () => {
  const GRADES = [3, 0, 2, 0, 1];

  it("считает весь набор на выдаче из пяти документов", () => {
    const s = rank(GRADES, 5, 3);
    expect(s.precision).toBeCloseTo(0.6, 12);
    expect(s.recall).toBeCloseTo(1, 12);
    expect(s.rr).toBeCloseTo(1, 12);
    expect(s.ap).toBeCloseTo((1 + 2 / 3 + 0.6) / 3, 12);
    expect(s.dcg).toBeCloseTo(7 + 1.5 + 1 / Math.log2(6), 10);
    expect(s.idcg).toBeCloseTo(7 + 3 / Math.log2(3) + 0.5, 10);
    expect(s.ndcg).toBeCloseTo(8.8868528072 / 9.3927892607, 8);
  });

  it("не меняет Precision@K от перестановки внутри верхушки, а NDCG меняет", () => {
    const top = rank([3, 1, 0], 3, 2);
    const flipped = rank([1, 3, 0], 3, 2);
    expect(flipped.precision).toBeCloseTo(top.precision ?? 0, 12);
    expect(flipped.ndcg ?? 0).toBeLessThan(top.ndcg ?? 0);
  });

  it("падает вдвое, когда первый релевантный уезжает на второе место", () => {
    expect(rank([0, 1], 2, 1).rr).toBeCloseTo(0.5, 12);
    expect(rank([0, 0], 2, 1).rr).toBe(0);
  });

  it("даёт единицу NDCG идеально упорядоченной выдаче", () => {
    expect(rank([3, 2, 1, 0], 4, 3).ndcg).toBeCloseTo(1, 12);
  });

  it("не даёт полноте превысить единицу при k больше числа релевантных", () => {
    const s = rank([1, 1, 0, 0], 4, 2);
    expect(s.recall).toBeCloseTo(1, 12);
    expect(s.ap).toBeCloseTo(1, 12);
  });

  it("не определяет NDCG на выдаче без единого релевантного документа", () => {
    expect(rank([0, 0, 0], 3, 0).ndcg).toBeNull();
    expect(rank([0, 0, 0], 3, 0).recall).toBeNull();
  });

  it("обрезает накопленную пользу по k", () => {
    expect(dcg([3, 3, 3], 1)).toBeCloseTo(7, 12);
    expect(dcg([3], 5)).toBeCloseTo(7, 12);
  });
});

describe("оформление чисел", () => {
  it("рисует прочерк вместо неопределённого значения", () => {
    expect(show(null)).toBe("—");
    expect(percent(null)).toBe("—");
    expect(show(0.12345)).toBe("0.123");
    expect(percent(0.12345)).toBe("12.3%");
  });
});
