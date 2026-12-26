import { describe, expect, it } from "vitest";

import { at, fitLeastAbsolute, fitLeastSquares, regress } from "./metrics-regression";

describe("метрики регрессии", () => {
  const PAIRS = [
    { y: 5, hat: 6 },
    { y: 8, hat: 8 },
    { y: 10, hat: 12 },
    { y: 12, hat: 10 },
  ];

  it("считает основной набор на разобранном в статье примере", () => {
    const s = regress(PAIRS);
    expect(s.mae).toBeCloseTo(1.25, 12);
    expect(s.mse).toBeCloseTo(2.25, 12);
    expect(s.rmse).toBeCloseTo(1.5, 12);
    expect(s.medae).toBeCloseTo(1.5, 12);
    expect(s.bias).toBeCloseTo(-0.25, 12);
    expect(s.r2).toBeCloseTo(1 - 9 / 26.75, 12);
  });

  it("считает процентные метрики на примере с продажами", () => {
    const sales = [
      { y: 100, hat: 95 },
      { y: 200, hat: 190 },
      { y: 150, hat: 160 },
      { y: 50, hat: 45 },
      { y: 100, hat: 110 },
    ];
    const s = regress(sales);
    expect(s.mape).toBeCloseTo(7.3333333333, 8);
    expect(s.wape).toBeCloseTo((40 / 600) * 100, 10);
  });

  it("считает SMAPE по формуле с диапазоном до 200 процентов", () => {
    const s = regress([
      { y: 120, hat: 100 },
      { y: 80, hat: 90 },
      { y: 200, hat: 180 },
      { y: 100, hat: 120 },
    ]);
    expect(s.smape).toBeCloseTo(14.6636645089, 8);

    // Полный промах: факт и прогноз разошлись как только можно.
    expect(regress([{ y: 1, hat: 0 }]).smape).toBeCloseTo(200, 10);
  });

  it("считает RMSLE со сдвигом на единицу", () => {
    const s = regress([
      { y: 100, hat: 110 },
      { y: 50, hat: 40 },
      { y: 80, hat: 90 },
    ]);
    expect(s.rmsle).toBeCloseTo(0.1528611, 6);
  });

  it("наказывает недооценку сильнее переоценки у RMSLE", () => {
    const under = regress([{ y: 100, hat: 50 }]).rmsle ?? 0;
    const over = regress([{ y: 100, hat: 150 }]).rmsle ?? 0;
    expect(under).toBeGreaterThan(over);
  });

  it("наказывает переоценку сильнее недооценки у MAPE", () => {
    // Ошибка по модулю одна и та же, а процент — разный.
    const over = regress([{ y: 100, hat: 150 }]).mape ?? 0;
    const under = regress([{ y: 150, hat: 100 }]).mape ?? 0;
    expect(over).toBeGreaterThan(under);
  });

  it("отказывается считать MAPE при нулевом факте и RMSLE при отрицательном", () => {
    expect(regress([{ y: 0, hat: 5 }]).mape).toBeNull();
    expect(regress([{ y: -3, hat: 5 }]).rmsle).toBeNull();
    // Остальные метрики при этом считаются.
    expect(regress([{ y: 0, hat: 5 }]).mae).toBeCloseTo(5, 12);
  });

  it("не определяет R² при постоянном факте", () => {
    expect(regress([{ y: 7, hat: 6 }, { y: 7, hat: 8 }]).r2).toBeNull();
  });

  it("уводит R² в минус, когда модель хуже среднего", () => {
    const s = regress([
      { y: 1, hat: 10 },
      { y: 2, hat: 20 },
      { y: 3, hat: 30 },
    ]);
    expect(s.r2 ?? 0).toBeLessThan(0);
  });

  it("разводит MAE и RMSE одним выбросом", () => {
    const clean = regress([
      { y: 10, hat: 11 },
      { y: 20, hat: 19 },
      { y: 30, hat: 31 },
      { y: 40, hat: 39 },
    ]);
    const spoiled = regress([
      { y: 10, hat: 11 },
      { y: 20, hat: 19 },
      { y: 30, hat: 31 },
      { y: 40, hat: 140 },
    ]);
    expect(clean.mae).toBeCloseTo(1, 12);
    expect(clean.rmse).toBeCloseTo(1, 12);
    // Один выброс: MAE вырос в 25 раз, RMSE — в пятьдесят, медиана не дрогнула.
    expect((spoiled.mae ?? 0) / (clean.mae ?? 1)).toBeCloseTo(25.75, 2);
    expect((spoiled.rmse ?? 0) / (clean.rmse ?? 1)).toBeGreaterThan(spoiled.mae ?? 0);
    expect(spoiled.medae).toBeCloseTo(clean.medae ?? 0, 12);
  });

  it("не считает ничего на пустом наборе", () => {
    expect(regress([]).mae).toBeNull();
  });
});

describe("подгонка прямой", () => {
  const CLEAN = [
    { x: 1, y: 2 },
    { x: 2, y: 4 },
    { x: 3, y: 6 },
    { x: 4, y: 8 },
    { x: 5, y: 10 },
  ];

  it("находит точную прямую по точкам, лежащим на прямой", () => {
    const line = fitLeastSquares(CLEAN);
    expect(line?.slope).toBeCloseTo(2, 10);
    expect(line?.intercept).toBeCloseTo(0, 10);
    expect(at(line ?? { slope: 0, intercept: 0 }, 6)).toBeCloseTo(12, 10);
  });

  it("не подгоняет прямую по одной точке и по вертикальному облаку", () => {
    expect(fitLeastSquares([{ x: 1, y: 1 }])).toBeNull();
    expect(fitLeastSquares([{ x: 1, y: 1 }, { x: 1, y: 5 }])).toBeNull();
    expect(fitLeastAbsolute([{ x: 1, y: 1 }])).toBeNull();
  });

  it("уводит МНК за выбросом, а МНМ оставляет на месте", () => {
    const spoiled = [...CLEAN, { x: 6, y: 60 }];
    const squares = fitLeastSquares(spoiled);
    const absolute = fitLeastAbsolute(spoiled);
    // Одна точка утащила наклон МНК далеко от двойки.
    expect(squares?.slope ?? 0).toBeGreaterThan(5);
    // МНМ удержал исходную зависимость: медиана выброса не замечает.
    expect(absolute?.slope ?? 0).toBeCloseTo(2, 2);
    expect(absolute?.intercept ?? 1).toBeCloseTo(0, 2);
  });

  it("совпадает с МНК там, где выбросов нет", () => {
    const noisy = [
      { x: 1, y: 2.2 },
      { x: 2, y: 3.8 },
      { x: 3, y: 6.1 },
      { x: 4, y: 7.9 },
      { x: 5, y: 10.1 },
    ];
    const squares = fitLeastSquares(noisy);
    const absolute = fitLeastAbsolute(noisy);
    expect(absolute?.slope ?? 0).toBeCloseTo(squares?.slope ?? 0, 1);
  });
});
