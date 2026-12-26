import { describe, expect, it } from "vitest";

import { batchGradient, curvature, gradient, loss, norm, optimum, type Params, ring, type Sample } from "./gd";
import { advance, start, trajectory } from "./gd-steps";
import { LINE, ZERO, near } from "./gd.samples";

/**
 * Числа спуска.
 *
 * Ожидания здесь не списаны с реализации: три точки на прямой `y = 2x` — тот
 * же пример, который в статье разобран вручную до последней цифры, а форма
 * чаши посчитана отдельно через собственные числа матрицы вторых
 * производных. Сойдись реализация с собой, но разойдись со статьёй — читатель
 * увидел бы в тексте одни числа, а на доске другие.
 */

/** Тот же наклон, но признак центрирован: чаша становится круглой. */
const CENTRED: readonly Sample[] = [
  { x: -1, y: 2 },
  { x: 0, y: 4 },
  { x: 1, y: 6 },
];

describe("потери и градиент", () => {
  it("считает потери в стартовой точке", () => {
    // Предсказания нулевые, промахи 2, 4 и 6: (4 + 16 + 36) / 3.
    near(loss(LINE, ZERO), 56 / 3);
  });

  it("считает потери нулём в точке решения", () => {
    near(loss(LINE, { w: 2, b: 0 }), 0);
  });

  it("считает градиент в стартовой точке", () => {
    const g = gradient(LINE, ZERO);
    near(g.w, -56 / 3);
    near(g.b, -8);
  });

  it("гасит градиент в точке решения", () => {
    expect(norm(gradient(LINE, { w: 2, b: 0 }))).toBeLessThan(1e-12);
  });

  it("сходится с численной производной", () => {
    const at: Params = { w: 0.7, b: -1.3 };
    const h = 1e-6;
    const byW =
      (loss(LINE, { w: at.w + h, b: at.b }) - loss(LINE, { w: at.w - h, b: at.b })) / (2 * h);
    const byB =
      (loss(LINE, { w: at.w, b: at.b + h }) - loss(LINE, { w: at.w, b: at.b - h })) / (2 * h);
    const g = gradient(LINE, at);
    near(g.w, byW, 4);
    near(g.b, byB, 4);
  });

  it("берёт градиент по части выборки", () => {
    // Батч из одного примера — вторая точка: ошибка −4, x = 2.
    const g = batchGradient(LINE, [1, 0, 2], 0, 1, ZERO);
    near(g.w, 2 * -4 * 2);
    near(g.b, 2 * -4);
  });

  it("совпадает с полным градиентом, когда батч — вся выборка", () => {
    const whole = batchGradient(LINE, [0, 1, 2], 0, 3, { w: 0.3, b: 0.4 });
    const full = gradient(LINE, { w: 0.3, b: 0.4 });
    near(whole.w, full.w);
    near(whole.b, full.b);
  });
});

describe("форма чаши", () => {
  it("находит дно напрямую", () => {
    const best = optimum(LINE);
    near(best.w, 2);
    near(best.b, 0);
  });

  it("описывает вытянутую ложбину числом обусловленности", () => {
    const curve = curvature(LINE);
    near(curve.big, 11.0929402, 6);
    near(curve.small, 0.24039313, 6);
    near(curve.kappa, 46.144996, 5);
    near(curve.limit, 0.180294851, 6);
  });

  it("делает чашу круглой, когда признак центрирован", () => {
    const curve = curvature(CENTRED);
    // Сумма x равна нулю, матрица диагональна: 2/n·Σx² = 4/3 и 2.
    near(curve.big, 2);
    near(curve.small, 4 / 3);
    near(curve.kappa, 1.5);
    near(curve.limit, 1);
  });

  it("ставит пологое направление вдоль смещения", () => {
    // Это и есть объяснение того, что видно в таблице статьи: наклон
    // доходит за пять шагов, а смещение ползёт сотнями.
    const curve = curvature(LINE);
    expect(Math.abs(curve.minor.b)).toBeGreaterThan(Math.abs(curve.minor.w));
    expect(Math.abs(curve.major.w)).toBeGreaterThan(Math.abs(curve.major.b));
  });

  it("рисует линию уровня ровно на заданной высоте", () => {
    const curve = curvature(LINE);
    const best = optimum(LINE);
    const delta = 0.75;
    for (const point of ring(curve, best, delta, 24)) {
      near(loss(LINE, point) - loss(LINE, best), delta, 8);
    }
  });
});

describe("шаг спуска", () => {
  it("повторяет разобранную в статье таблицу", () => {
    const table: readonly (readonly [number, number, number])[] = [
      [0, 0, 18.6667],
      [1.8667, 0.8, 0.2963],
      [1.6711, 0.6933, 0.0734],
      [1.7007, 0.6862, 0.0674],
      [1.7056, 0.6687, 0.0642],
      [1.7129, 0.6527, 0.0611],
    ];

    let run = start(ZERO);
    for (const [w, b, value] of table) {
      near(run.p.w, w, 4);
      near(run.p.b, b, 4);
      near(loss(LINE, run.p), value, 4);
      run = advance(LINE, run, "plain", 0.1);
    }
  });

  it("доводит смещение до нуля к трёхсотой итерации", () => {
    const run = trajectory(LINE, ZERO, "plain", 0.1, 300);
    near(run.p.w, 1.9998, 4);
    near(run.p.b, 0.0005, 4);
  });

  it("расходится за порогом устойчивости", () => {
    const curve = curvature(LINE);
    const below = trajectory(LINE, { w: 0, b: 3 }, "plain", curve.limit * 0.95, 4000);
    const above = trajectory(LINE, { w: 0, b: 3 }, "plain", curve.limit * 1.05, 4000);

    expect(below.outcome).not.toBe("diverged");
    expect(loss(LINE, below.p)).toBeLessThan(1e-3);
    expect(above.outcome).toBe("diverged");
  });

  it("держит след и номер шага", () => {
    const run = trajectory(LINE, ZERO, "plain", 0.1, 5);
    expect(run.step).toBe(5);
    expect(run.trail).toHaveLength(6);
  });

  it("останавливается, когда градиент погас", () => {
    const run = advance(LINE, start({ w: 2, b: 0 }), "plain", 0.1);
    expect(run.outcome).toBe("settled");
  });
});
