import { describe, expect, it } from "vitest";

import { loss, optimum } from "./gd";
import { advance, type Method, start, trajectory } from "./gd-steps";
import { cloud, shuffle } from "./gd-random";
import { LINE, ZERO, near } from "./gd.samples";

describe("правила шага", () => {
  it("делает первый шаг Adam длиной ровно в скорость обучения", () => {
    // Поправка на разгон делит первый момент на (1 − β₁) и второй на
    // (1 − β₂): остаются g и g², и отношение вырождается в знак.
    const rate = 0.05;
    const run = advance(LINE, start(ZERO), "adam", rate);
    near(Math.abs(run.p.w), rate, 6);
    near(Math.abs(run.p.b), rate, 6);
  });

  it("сначала проскакивает с инерцией, а обгоняет позже", () => {
    // Обычный порядок изложения — «momentum ускоряет» — верен не с первого
    // шага. Накопленная скорость сперва проносит точку мимо дна поперёк
    // ложбины, и на коротком забеге инерция проигрывает. Доска показывает
    // именно это, поэтому обе половины закреплены тестом.
    const rate = 0.05;
    const early = 60;
    const late = 120;
    expect(loss(LINE, trajectory(LINE, ZERO, "momentum", rate, early).p)).toBeGreaterThan(
      loss(LINE, trajectory(LINE, ZERO, "plain", rate, early).p),
    );
    expect(loss(LINE, trajectory(LINE, ZERO, "momentum", rate, late).p)).toBeLessThan(
      loss(LINE, trajectory(LINE, ZERO, "plain", rate, late).p),
    );
  });

  it("ставит Nesterov впереди всех на вытянутой чаше", () => {
    const rate = 0.05;
    const steps = 120;
    const best = loss(LINE, trajectory(LINE, ZERO, "nesterov", rate, steps).p);
    for (const method of ["plain", "momentum", "rmsprop", "adam"] as Method[]) {
      expect(best).toBeLessThan(loss(LINE, trajectory(LINE, ZERO, method, rate, steps).p));
    }
  });

  it("выходит у Adam медленнее обычного спуска на первой сотне шагов", () => {
    // Первые шаги Adam близки к η·sign(g) независимо от величины градиента:
    // там, где обычный спуск съедает почти всю ошибку одним махом, Adam идёт
    // ровными мелкими шагами. Это не дефект и не превосходство, а разный
    // масштаб шага, и статья обязана показать обе стороны.
    const rate = 0.05;
    const steps = 60;
    expect(loss(LINE, trajectory(LINE, ZERO, "adam", rate, steps).p)).toBeGreaterThan(
      loss(LINE, trajectory(LINE, ZERO, "plain", rate, steps).p),
    );
  });

  it("оставляет адаптивные правила кружить вокруг дна на постоянном шаге", () => {
    // RMSprop с неизменной скоростью обучения не садится в минимум: он
    // выходит на орбиту, радиус которой задаёт сам η. Уменьшили шаг вдвое —
    // остаточные потери упали вчетверо. Отсюда и расписания скорости
    // обучения: без них адаптивное правило застревает не в рельефе, а в
    // собственном шаге.
    const far = loss(LINE, trajectory(LINE, ZERO, "rmsprop", 0.01, 4000).p);
    const near2 = loss(LINE, trajectory(LINE, ZERO, "rmsprop", 0.005, 4000).p);
    expect(far).toBeGreaterThan(1e-5);
    expect(near2).toBeLessThan(far / 3);
  });

  it("никуда не идёт при нулевой скорости обучения", () => {
    for (const method of ["plain", "momentum", "nesterov", "rmsprop", "adam"] as Method[]) {
      const run = trajectory(LINE, { w: 0.5, b: 0.5 }, method, 0, 10);
      near(run.p.w, 0.5);
      near(run.p.b, 0.5);
    }
  });

  it("сходится каждым правилом при подходящем шаге", () => {
    const setup: readonly (readonly [Method, number])[] = [
      ["plain", 0.05],
      ["momentum", 0.01],
      ["nesterov", 0.01],
      ["rmsprop", 0.005],
      ["adam", 0.05],
    ];
    for (const [method, rate] of setup) {
      const run = trajectory(LINE, ZERO, method, rate, 4000);
      expect(loss(LINE, run.p)).toBeLessThan(1e-3);
    }
  });
});

describe("воспроизводимая случайность", () => {
  it("даёт перестановку", () => {
    const order = shuffle(12, 7);
    expect([...order].sort((a, b) => a - b)).toEqual([...Array(12).keys()]);
  });

  it("повторяется на том же зерне и меняется на другом", () => {
    expect(shuffle(20, 3)).toEqual(shuffle(20, 3));
    expect(shuffle(20, 3)).not.toEqual(shuffle(20, 4));
  });

  it("строит облако вокруг заданной прямой", () => {
    const points = cloud(400, 3, 5, 2, 0, 10, 11);
    const best = optimum(points);
    // Четырёхсот точек хватает, чтобы оценки сошлись к заданным с точностью
    // до десятых: иначе доска показывала бы не тот минимум, что обещан.
    expect(Math.abs(best.w - 3)).toBeLessThan(0.3);
    expect(Math.abs(best.b - 5)).toBeLessThan(0.7);
  });

  it("повторяет облако на том же зерне", () => {
    expect(cloud(30, 1, 0, 1, 0, 5, 2)).toEqual(cloud(30, 1, 0, 1, 0, 5, 2));
  });
});
