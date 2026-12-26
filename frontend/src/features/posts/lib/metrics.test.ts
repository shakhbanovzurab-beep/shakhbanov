import { describe, expect, it } from "vitest";

import { areaUnder, averagePrecision, brier, confuse, derive, fBeta, kappa, logLoss, mcc, prCurve, rocAuc, rocCurve, type Scored } from "./metrics";
import { sample } from "./metrics-sample";

/** Пример из статьи: восемь объектов, четыре клетки матрицы известны. */
const CM = { tp: 4, fp: 1, fn: 1, tn: 2 } as const;

/** Десять транзакций, отсортированные по убыванию балла. */
const RANKED: Scored[] = [
  { score: 1, label: 1 },
  { score: 0.9, label: 1 },
  { score: 0.8, label: 0 },
  { score: 0.7, label: 1 },
  { score: 0.6, label: 0 },
  { score: 0.5, label: 1 },
  { score: 0.4, label: 0 },
  { score: 0.3, label: 0 },
  { score: 0.2, label: 0 },
  { score: 0.1, label: 0 },
];

describe("метрики из матрицы ошибок", () => {
  it("считает пороговые метрики на разобранном в статье примере", () => {
    const s = derive(CM);
    expect(s.total).toBe(8);
    expect(s.accuracy).toBeCloseTo(0.75, 12);
    expect(s.errorRate).toBeCloseTo(0.25, 12);
    expect(s.precision).toBeCloseTo(0.8, 12);
    expect(s.recall).toBeCloseTo(0.8, 12);
    expect(s.specificity).toBeCloseTo(2 / 3, 12);
    expect(s.npv).toBeCloseTo(2 / 3, 12);
    expect(s.fpr).toBeCloseTo(1 / 3, 12);
    expect(s.f1).toBeCloseTo(0.8, 12);
    expect(s.balanced).toBeCloseTo((0.8 + 2 / 3) / 2, 12);
    expect(s.prevalence).toBeCloseTo(0.625, 12);
    expect(s.youden).toBeCloseTo(0.8 + 2 / 3 - 1, 12);
  });

  it("считает MCC и каппу по тем же четырём числам", () => {
    expect(mcc(CM)).toBeCloseTo(7 / 15, 12);
    expect(kappa(CM)).toBeCloseTo(0.21875 / 0.46875, 12);
  });

  it("возвращает прочерк вместо точности, когда положительных предсказаний нет", () => {
    const s = derive({ tp: 0, fp: 0, fn: 7, tn: 93 });
    expect(s.precision).toBeNull();
    expect(s.f1).toBeNull();
    expect(s.mcc).toBeNull();
    // Accuracy при этом считается и выглядит прекрасно — в этом вся суть.
    expect(s.accuracy).toBeCloseTo(0.93, 12);
    expect(s.recall).toBe(0);
  });

  it("не путает неопределённость с нулём у полноты", () => {
    const s = derive({ tp: 0, fp: 5, fn: 0, tn: 95 });
    expect(s.recall).toBeNull();
    expect(s.precision).toBe(0);
    expect(s.balanced).toBeNull();
  });

  it("не считает ничего на пустой выборке", () => {
    const s = derive({ tp: 0, fp: 0, fn: 0, tn: 0 });
    expect(s.accuracy).toBeNull();
    expect(s.prevalence).toBeNull();
    expect(s.kappa).toBeNull();
  });

  it("сдвигает F-меру в сторону полноты при росте беты", () => {
    const precision = 0.9;
    const recall = 0.5;
    expect(fBeta(precision, recall, 1)).toBeCloseTo((2 * 0.45) / 1.4, 12);
    expect(fBeta(precision, recall, 2)).toBeLessThan(fBeta(precision, recall, 1) ?? 0);
    expect(fBeta(precision, recall, 0.5)).toBeGreaterThan(fBeta(precision, recall, 1) ?? 0);
    // F₂ ближе к полноте, F₀.₅ — к точности.
    expect(fBeta(precision, recall, 2)).toBeCloseTo(
      (5 * precision * recall) / (4 * precision + recall),
      12,
    );
  });

  it("не делит на ноль, когда точность и полнота обе нулевые", () => {
    expect(fBeta(0, 0, 1)).toBeNull();
  });
});

describe("матрица ошибок при пороге", () => {
  it("относит объект с баллом ровно на пороге к положительным", () => {
    expect(confuse([{ score: 0.5, label: 1 }], 0.5)).toEqual({ tp: 1, fp: 0, fn: 0, tn: 0 });
  });

  it("при пороге ниже всех баллов называет положительными всех", () => {
    expect(confuse(RANKED, 0)).toEqual({ tp: 4, fp: 6, fn: 0, tn: 0 });
  });

  it("при пороге выше всех баллов не называет положительным никого", () => {
    expect(confuse(RANKED, 2)).toEqual({ tp: 0, fp: 0, fn: 4, tn: 6 });
  });
});

describe("ROC и PR", () => {
  it("считает ROC-AUC как долю верно упорядоченных пар", () => {
    // Четыре положительных, шесть отрицательных: 21 правильная пара из 24.
    expect(rocAuc(RANKED)).toBeCloseTo(21 / 24, 12);
  });

  it("начинает ROC-кривую в нуле и заканчивает в единице", () => {
    const curve = rocCurve(RANKED);
    expect(curve[0]).toMatchObject({ x: 0, y: 0 });
    expect(curve[curve.length - 1]).toMatchObject({ x: 1, y: 1 });
  });

  it("даёт ровно 0.5 случайному порядку и 1 идеальному", () => {
    const perfect: Scored[] = [
      { score: 0.9, label: 1 },
      { score: 0.8, label: 1 },
      { score: 0.2, label: 0 },
      { score: 0.1, label: 0 },
    ];
    expect(rocAuc(perfect)).toBeCloseTo(1, 12);

    // Все баллы совпали: модель не различает объекты вовсе.
    const tied: Scored[] = [
      { score: 0.5, label: 1 },
      { score: 0.5, label: 0 },
      { score: 0.5, label: 1 },
      { score: 0.5, label: 0 },
    ];
    expect(rocAuc(tied)).toBeCloseTo(0.5, 12);
  });

  it("не определяет ROC-AUC, когда класс в выборке один", () => {
    expect(rocAuc([{ score: 0.4, label: 1 }])).toBeNull();
    expect(areaUnder([{ x: 0, y: 0, threshold: 1 }])).toBeNull();
  });

  it("считает AP суммой приростов полноты, а не трапециями", () => {
    // 0.25·1 + 0.25·1 + 0.25·0.75 + 0.25·(4/6) = 0.8541(6)
    expect(averagePrecision(RANKED)).toBeCloseTo(0.25 + 0.25 + 0.1875 + 0.25 * (4 / 6), 12);
  });

  it("не начинает PR-кривую с выдуманной точки (0, 1)", () => {
    const curve = prCurve(RANKED);
    expect(curve[0].x).toBeGreaterThan(0);
    expect(curve[curve.length - 1].x).toBeCloseTo(1, 12);
  });

  it("опускает AP к доле положительных у случайной модели", () => {
    const noise = sample({ size: 4000, prevalence: 0.1, separation: 0, seed: 7 });
    expect(rocAuc(noise) ?? 0).toBeCloseTo(0.5, 1);
    expect(averagePrecision(noise) ?? 0).toBeCloseTo(0.1, 1);
  });
});

describe("вероятностные метрики", () => {
  it("считает Log Loss на разобранном в статье примере", () => {
    const data: Scored[] = [
      { score: 0.8, label: 1 },
      { score: 0.3, label: 0 },
      { score: 0.6, label: 1 },
      { score: 0.9, label: 1 },
      { score: 0.2, label: 0 },
    ];
    expect(logLoss(data)).toBeCloseTo(0.2838296372, 9);
    expect(brier(data)).toBeCloseTo((0.04 + 0.09 + 0.16 + 0.01 + 0.04) / 5, 12);
  });

  it("не уходит в бесконечность на уверенной ошибке", () => {
    const value = logLoss([{ score: 0, label: 1 }]);
    expect(value).not.toBeNull();
    expect(Number.isFinite(value ?? Number.POSITIVE_INFINITY)).toBe(true);
  });
});

describe("порождение выборки", () => {
  it("повторяется при том же зерне", () => {
    const options = { size: 50, prevalence: 0.2, separation: 2, seed: 42 } as const;
    expect(sample(options)).toEqual(sample(options));
  });

  it("выдерживает долю положительных точно, а не в среднем", () => {
    const data = sample({ size: 400, prevalence: 0.05, separation: 2, seed: 1 });
    expect(data.filter((item) => item.label === 1)).toHaveLength(20);
  });

  it("улучшает разделение вместе с ростом расстояния между облаками", () => {
    const weak = rocAuc(sample({ size: 800, prevalence: 0.3, separation: 0.5, seed: 3 })) ?? 0;
    const strong = rocAuc(sample({ size: 800, prevalence: 0.3, separation: 3, seed: 3 })) ?? 0;
    expect(strong).toBeGreaterThan(weak);
    expect(strong).toBeGreaterThan(0.9);
  });

  it("держит баллы в пределах вероятности", () => {
    for (const { score } of sample({ size: 200, prevalence: 0.5, separation: 4, seed: 9 })) {
      expect(score).toBeGreaterThan(0);
      expect(score).toBeLessThan(1);
    }
  });
});
